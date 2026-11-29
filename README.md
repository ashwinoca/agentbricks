# Facility Search Agent (Databricks Genie Agent)

A Databricks Genie Agent that looks up healthcare facilities by name using the vector search index
`healthcare.hco.facility_name_search_index` (column `facility_name_embedding`, `gte-large-en`, 1024 dims).

When a user asks about a facility, the agent first checks whether it exists:

- **Found:** it returns the facility ID, name, type and full address. Small typos still match, and city/state filters are optional.
- **Not found:** it replies `Facility <name> is not available.`

## How it works

| File | What it is |
|---|---|
| `sql/01_search_facility_function.sql` | Unity Catalog SQL functions. `search_facility(search_name, search_city, search_state)` embeds the name with `databricks-gte-large-en`, gets candidates from `vector_search()` (ANN and HYBRID), checks that a candidate's name really matches, and returns `FOUND` rows or a single `NOT_AVAILABLE` row with the message. |
| `genie/facility_search_agent.json` | The Genie Agent definition (`serialized_space`). It attaches the facilities table, the vector index and `search_facility`, with instructions to always call the function first. |

## Deploy

```bash
PROFILE=<your-profile>
WAREHOUSE_ID=$(databricks experimental aitools tools get-default-warehouse --profile $PROFILE)

# 1. Create the UC functions (run each CREATE statement in the SQL file, e.g. in the SQL editor)

# 2. Create the Genie Agent
databricks workspace mkdirs /Workspace/Users/<you>/genie_agents --profile $PROFILE
databricks genie create-space --profile $PROFILE --json "{
  \"warehouse_id\": \"$WAREHOUSE_ID\",
  \"title\": \"Facility Search Agent\",
  \"description\": \"Searches healthcare facilities by name using the facility_name_search_index vector index and tells you whether the facility is available.\",
  \"parent_path\": \"/Workspace/Users/<you>/genie_agents\",
  \"serialized_space\": $(jq -c . genie/facility_search_agent.json | jq -Rs .)
}"

# 3. Update an existing agent after editing the JSON
databricks genie update-space <SPACE_ID> --profile $PROFILE \
  --json "{\"serialized_space\": $(jq -c . genie/facility_search_agent.json | jq -Rs .)}"
```

## Requirements

- Vector search index `healthcare.hco.facility_name_search_index` (Delta Sync with self-managed embeddings) on a Standard endpoint
- The `databricks-gte-large-en` Foundation Model endpoint
- A SQL warehouse
- Users of the agent need EXECUTE on `healthcare.hco.search_facility` and SELECT on the index and on `healthcare.hco.healthcare_facilities_embeddings`

## Notes

- The vector index must be listed in the agent's data sources. Otherwise Genie's query token can't read it and calls fail with `PERMISSION_DENIED`.
- Genie sometimes passes the string `'NULL'` for an unset argument, so the function treats `'NULL'` and `''` as "no filter".
