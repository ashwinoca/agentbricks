-- Gold: facility rows with gte-large-en embeddings (1024 dims). Source table of the vector index.
-- Change data feed is required for the Delta Sync vector index.
CREATE OR REFRESH MATERIALIZED VIEW healthcare_facilities_embeddings
COMMENT 'Healthcare facilities with facility_name and full_address embeddings (gte-large-en, 1024 dims).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
AS SELECT
  f.*,
  ai_query('${embedding_endpoint}', f.facility_name) AS facility_name_embedding,
  ai_query('${embedding_endpoint}', f.full_address)  AS full_address_embedding
FROM healthcare_facilities f;
