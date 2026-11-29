# Facility Search Agent (Databricks Asset Bundle)

An end-to-end Databricks solution that loads a healthcare facility CSV, generates embeddings, indexes them in Vector Search, and serves a **Genie Agent** that searches facilities by name.

When a user asks about a facility, the agent first checks whether it exists:

- **Found:** it returns the facility ID, name, type and full address. Small typos still match, and city/state filters are optional.
- **Not found:** it replies `Facility <name> is not available.`

## Architecture

```
dataset/healthcare_facilities_10000.csv
        │  copy_dataset (job task)
        ▼
/Volumes/<catalog>/<schema>/landing/facilities/
        │  facility_etl (Lakeflow pipeline, serverless, SQL)
        ▼
healthcare_facilities_raw          streaming table  (Auto Loader)
healthcare_facilities              materialized view (cleaned, 1 row per facility_id, expectations)
healthcare_facilities_embeddings   materialized view (ai_query gte-large-en, 1024 dims, CDF on)
        │  ensure_vector_index (job task)
        ▼
facility_name_search_index         Delta Sync, HYBRID, facility_name_embedding
        │  create_functions (job task)
        ▼
search_facility()                  UC SQL function: vector_search + name verification
        │  ensure_genie_space (job task)
        ▼
Facility Search Agent              Genie Agent that calls search_facility()
```

## Repository layout

| Path | What it is |
|---|---|
| `databricks.yml` | Bundle definition, variables and `dev` / `prod` targets |
| `resources/facility_storage.yml` | Schema and the `landing` volume |
| `resources/facility_etl.pipeline.yml` | Lakeflow pipeline definition |
| `resources/facility_setup.job.yml` | Setup job. The **vector index configuration** is here (`ensure_vector_index` parameters). |
| `src/pipelines/facility_etl/transformations/` | Pipeline SQL: load the CSV, clean it, generate embeddings |
| `src/sql/search_facility_functions.sql` | UC functions `normalize_facility_name` and `search_facility` (`{{catalog}}` / `{{schema}}` placeholders) |
| `src/jobs/` | Job task scripts: copy the dataset, create/sync the index, create the functions, create/update the Genie Agent |
| `genie/facility_search_agent.json` | Genie Agent definition (`serialized_space` template) |
| `dataset/` | Source CSV (10,000 facilities) |

## Deploy and run

```bash
databricks bundle validate --strict -t dev
databricks bundle deploy -t dev               # schema, volume, pipeline, job
databricks bundle run facility_setup -t dev   # load, embeddings, index, functions, Genie Agent
```

Run `facility_setup` again after adding or changing CSV files in `dataset/`. Auto Loader picks up only new files, the embeddings are rebuilt, and the index is synced.

### Targets

| Target | Schema | Notes |
|---|---|---|
| `dev` (default) | `healthcare.dev_<user>_hco_dev` | Development mode prefixes the schema, job and pipeline names. Reuses the vector search endpoint `facility_search_endpoint`. Genie Agent title: "Facility Search Agent (dev)". |
| `prod` | `healthcare.hco` | Also manages the `facility_search_endpoint` endpoint. If these objects already exist, bind them first (`databricks bundle deployment bind ...`). Existing tables with the pipeline's table names must be dropped or renamed so the pipeline can own them. |

The index and the Genie Agent are created by job tasks rather than as bundle resources. Both check that their source tables exist when they're created, and those tables only exist after the pipeline has run.

## Requirements

- Catalog `healthcare`, plus permission to create schemas in it
- A vector search endpoint (`facility_search_endpoint`, Standard) for `dev`
- The `databricks-gte-large-en` Foundation Model endpoint (same model as `system.ai.gte-large-en`)
- SQL warehouse "Serverless Starter Warehouse". Change `warehouse_id` in `databricks.yml` to use a different one.
- Users of the agent need EXECUTE on `search_facility` and SELECT on the index and on `healthcare_facilities_embeddings`

## Notes

- The vector index is listed as a data source of the Genie Agent. Otherwise Genie's query token can't read it and calls fail with `PERMISSION_DENIED`.
- Genie sometimes passes the string `'NULL'` for an unset argument, so `search_facility` treats `'NULL'` and `''` as "no filter".
- `healthcare_facilities_embeddings` is a materialized view, so each pipeline update recomputes every embedding (about 20,000 calls for 10,000 rows).
