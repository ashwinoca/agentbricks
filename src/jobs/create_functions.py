"""Create the UC functions in src/sql/search_facility_functions.sql for the target catalog/schema."""

import argparse
import re
from pathlib import Path

from pyspark.sql import SparkSession

parser = argparse.ArgumentParser()
parser.add_argument("--sql_file", required=True)
parser.add_argument("--catalog", required=True)
parser.add_argument("--schema", required=True)
parser.add_argument("--embedding_endpoint", required=True)
args = parser.parse_args()

sql = Path(args.sql_file).read_text()
for key in ("catalog", "schema", "embedding_endpoint"):
    sql = sql.replace("{{" + key + "}}", getattr(args, key))

# Drop comment-only lines, then split on ';' at the end of a line.
sql = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
statements = [s.strip() for s in re.split(r";\s*$", sql, flags=re.MULTILINE) if s.strip()]

spark = SparkSession.builder.getOrCreate()
for stmt in statements:
    print(stmt.splitlines()[0])
    spark.sql(stmt)

# Smoke test: the function must run and return a status row.
row = spark.sql(
    f"SELECT status FROM {args.catalog}.{args.schema}.search_facility('__no_such_facility__')"
).first()
assert row and row.status == "NOT_AVAILABLE", f"unexpected smoke-test result: {row}"
print("search_facility smoke test passed")
