"""Create the facility vector search index if it does not exist, otherwise sync it; then wait until it is online.

The index is created here instead of as a bundle resource because its source table is built by the
Lakeflow pipeline, which has not run yet when the bundle is first deployed.

Index configuration (all passed by the job, see resources/facility_setup.job.yml):
  Delta Sync index on <catalog>.<schema>.healthcare_facilities_embeddings, primary key facility_id,
  self-managed embeddings in facility_name_embedding (1024 dims, gte-large-en), HYBRID subtype
  (vector + keyword search), TRIGGERED sync.
"""

import argparse
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

parser = argparse.ArgumentParser()
parser.add_argument("--index_name", required=True)
parser.add_argument("--endpoint_name", required=True)
parser.add_argument("--source_table", required=True)
parser.add_argument("--primary_key", default="facility_id")
parser.add_argument("--embedding_column", default="facility_name_embedding")
parser.add_argument("--embedding_dimension", type=int, default=1024)
parser.add_argument("--index_subtype", default="HYBRID")
parser.add_argument("--pipeline_type", default="TRIGGERED")
parser.add_argument("--timeout_minutes", type=int, default=60)
args = parser.parse_args()

w = WorkspaceClient()
api = w.api_client
base = "/api/2.0/vector-search/indexes"


def get_index():
    try:
        return api.do("GET", f"{base}/{args.index_name}")
    except NotFound:
        return None


index = get_index()
if index is None:
    print(f"Creating index {args.index_name} on endpoint {args.endpoint_name}")
    api.do("POST", base, body={
        "name": args.index_name,
        "endpoint_name": args.endpoint_name,
        "primary_key": args.primary_key,
        "index_type": "DELTA_SYNC",
        "index_subtype": args.index_subtype,
        "delta_sync_index_spec": {
            "source_table": args.source_table,
            "pipeline_type": args.pipeline_type,
            "embedding_vector_columns": [
                {"name": args.embedding_column, "embedding_dimension": args.embedding_dimension}
            ],
        },
    })
else:
    print(f"Index {args.index_name} exists; triggering sync")
    for attempt in range(30):
        try:
            api.do("POST", f"{base}/{args.index_name}/sync")
            break
        except Exception as e:  # e.g. index still provisioning or a sync already running
            print(f"  sync not accepted yet ({e}); retrying")
            time.sleep(30)

# Wait for the initial build / sync to finish.
deadline = time.time() + args.timeout_minutes * 60
time.sleep(30)
while True:
    status = (get_index() or {}).get("status", {})
    state = status.get("detailed_state", "")
    print(f"state={state} ready={status.get('ready')} rows={status.get('indexed_row_count')}")
    if status.get("ready") and state in ("ONLINE_NO_PENDING_UPDATE", "ONLINE"):
        break
    if "FAILED" in state:
        raise RuntimeError(f"Index {args.index_name} failed: {status.get('message')}")
    if time.time() > deadline:
        raise TimeoutError(f"Index {args.index_name} not online after {args.timeout_minutes} min ({state})")
    time.sleep(30)

from pyspark.sql import SparkSession  # noqa: E402

spark = SparkSession.builder.getOrCreate()
expected = spark.table(args.source_table).count()
indexed = status.get("indexed_row_count")
print(f"Index online: {indexed} rows indexed, {expected} rows in {args.source_table}")
if indexed is not None and int(indexed) != expected:
    raise RuntimeError(f"Index has {indexed} rows but {args.source_table} has {expected}")
