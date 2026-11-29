-- Silver: cleaned facility directory, one row per facility_id (latest file wins).
CREATE OR REFRESH MATERIALIZED VIEW healthcare_facilities (
  CONSTRAINT facility_id_present   EXPECT (facility_id IS NOT NULL)                                  ON VIOLATION DROP ROW,
  CONSTRAINT facility_name_present EXPECT (facility_name IS NOT NULL AND trim(facility_name) <> '') ON VIOLATION DROP ROW
)
COMMENT 'Healthcare facility (HCO) directory, deduplicated by facility_id.'
AS SELECT
  trim(facility_id)    AS facility_id,
  trim(facility_name)  AS facility_name,
  trim(facility_type)  AS facility_type,
  trim(street_address) AS street_address,
  trim(city)           AS city,
  upper(trim(state))   AS state,
  postal_code,
  trim(full_address)   AS full_address
FROM healthcare_facilities_raw
QUALIFY row_number() OVER (
  PARTITION BY trim(facility_id)
  ORDER BY source_file_modified_at DESC, ingested_at DESC
) = 1;
