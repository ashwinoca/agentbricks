-- Bronze: incrementally ingest facility CSV files from the landing volume (Auto Loader).
CREATE OR REFRESH STREAMING TABLE healthcare_facilities_raw
COMMENT 'Raw healthcare facility rows ingested from CSV files in the landing volume.'
AS SELECT
  *,
  _metadata.file_path              AS source_file,
  _metadata.file_modification_time AS source_file_modified_at,
  current_timestamp()              AS ingested_at
FROM STREAM read_files(
  '${landing_path}',
  format      => 'csv',
  header      => true,
  schemaHints => 'facility_id STRING, facility_name STRING, facility_type STRING, street_address STRING, city STRING, state STRING, postal_code INT, full_address STRING'
);
