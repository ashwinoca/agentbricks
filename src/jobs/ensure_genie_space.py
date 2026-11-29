"""Create or update the "Facility Search Agent" Genie Agent from genie/facility_search_agent.json.

Runs after the tables, index and functions exist: Genie checks every data source at create time,
so the agent can't be a bundle resource deployed before the pipeline has run.
The space is found by title (unique per target, e.g. "Facility Search Agent (dev)") and updated in place
on later runs.
"""

import argparse
import json
from pathlib import Path

from databricks.sdk import WorkspaceClient

parser = argparse.ArgumentParser()
parser.add_argument("--template", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--warehouse_id", required=True)
parser.add_argument("--parent_path", required=True)
parser.add_argument("--title", default="Facility Search Agent")
args = parser.parse_args()

space = Path(args.template).read_text()
space = space.replace("{{catalog}}", args.catalog).replace("{{schema}}", args.schema)
serialized_space = json.dumps(json.loads(space))  # validate + compact

description = (
    "Searches healthcare facilities (HCO) by name using the vector index "
    f"{args.catalog}.{args.schema}.facility_name_search_index and tells you whether the facility is available."
)

w = WorkspaceClient()
api = w.api_client
w.workspace.mkdirs(args.parent_path)

# Find an existing space with this title.
matches, token = [], None
while True:
    page = api.do("GET", "/api/2.0/genie/spaces", query={"page_token": token} if token else None)
    matches += [s for s in page.get("spaces", []) if s.get("title") == args.title]
    token = page.get("next_page_token")
    if not token:
        break
if len(matches) > 1:
    raise RuntimeError(f"{len(matches)} Genie Agents are titled '{args.title}'; rename or trash the extras")
existing = matches[0] if matches else None

body = {
    "title": args.title,
    "description": description,
    "warehouse_id": args.warehouse_id,
    "serialized_space": serialized_space,
}
if existing:
    space_id = existing["space_id"]
    api.do("PATCH", f"/api/2.0/genie/spaces/{space_id}", body=body)
    print(f"Updated Genie Agent {space_id}")
else:
    res = api.do("POST", "/api/2.0/genie/spaces", body={**body, "parent_path": args.parent_path})
    space_id = res["space_id"]
    print(f"Created Genie Agent {space_id}")

print(f"Open: {w.config.host.rstrip('/')}/genie/rooms/{space_id}")
