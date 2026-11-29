-- UC functions used as the Genie Agent's facility search tool.
-- search_facility() queries {{catalog}}.{{schema}}.facility_name_search_index (facility_name_embedding,
-- gte-large-en, 1024 dims) and verifies the candidates so the agent can tell "present" from "not available".
--
-- Placeholders {{catalog}}, {{schema}}, {{embedding_endpoint}} are filled in by src/jobs/create_functions.py.
-- Each statement must end with ';' at the end of a line.

-- Normalizes a facility name for comparison: lowercase, punctuation removed, centre -> center.
CREATE OR REPLACE FUNCTION {{catalog}}.{{schema}}.normalize_facility_name(name STRING)
RETURNS STRING
COMMENT 'Normalizes a facility name (lowercase, no punctuation, centre->center) for matching.'
RETURN trim(regexp_replace(
         regexp_replace(
           regexp_replace(lower(replace(name, '&', ' and ')), '[^a-z0-9 ]', ' '),
           '\\bcentre\\b', 'center'),
         ' +', ' '));

CREATE OR REPLACE FUNCTION {{catalog}}.{{schema}}.search_facility(
  search_name  STRING COMMENT 'Facility name to look up, e.g. "Noble Regional Wellness Center". Name only, no city or state.',
  search_city  STRING DEFAULT NULL COMMENT 'Optional city the user mentioned, e.g. "Denver". NULL if not given.',
  search_state STRING DEFAULT NULL COMMENT 'Optional state code the user mentioned, e.g. "CO". NULL if not given.'
)
RETURNS TABLE (
  status        STRING COMMENT 'FOUND when the facility exists, NOT_AVAILABLE when it does not.',
  message       STRING COMMENT 'Message to show the user when status is NOT_AVAILABLE.',
  facility_id   STRING,
  facility_name STRING,
  facility_type STRING,
  full_address  STRING,
  city          STRING,
  state         STRING,
  postal_code   INT,
  match_score   DOUBLE COMMENT 'Name similarity 0-1 (1 = exact name match).'
)
COMMENT 'Checks whether a healthcare facility exists in the facility directory and returns its details. Always call this before answering any question about a facility. Returns status FOUND with the matching facilities, or a single NOT_AVAILABLE row with the message to return.'
RETURN
  WITH candidates AS (
    -- Semantic candidates (handles typos / wording) ...
    SELECT facility_id, facility_name, facility_type, full_address, city, state, postal_code
    FROM vector_search(
      index        => '{{catalog}}.{{schema}}.facility_name_search_index',
      query_vector => ai_query('{{embedding_endpoint}}', search_name, returnType => 'ARRAY<DOUBLE>'),
      num_results  => 20)
    UNION
    -- ... plus keyword candidates (exact words in the name).
    SELECT facility_id, facility_name, facility_type, full_address, city, state, postal_code
    FROM vector_search(
      index        => '{{catalog}}.{{schema}}.facility_name_search_index',
      query_vector => ai_query('{{embedding_endpoint}}', search_name, returnType => 'ARRAY<DOUBLE>'),
      query_text   => search_name,
      query_type   => 'HYBRID',
      num_results  => 20)
  ),
  scored AS (
    SELECT c.*,
           {{catalog}}.{{schema}}.normalize_facility_name(search_name)     AS qn,
           {{catalog}}.{{schema}}.normalize_facility_name(c.facility_name) AS fn
    FROM candidates c
    -- Genie sometimes passes the string 'NULL' or '' for "no filter"; treat those as no filter.
    WHERE (coalesce(upper(trim(search_city)), 'NULL')  IN ('NULL', '') OR lower(trim(c.city))  = lower(trim(search_city)))
      AND (coalesce(upper(trim(search_state)), 'NULL') IN ('NULL', '') OR lower(trim(c.state)) = lower(trim(search_state)))
  ),
  verified AS (
    SELECT *,
           CASE
             WHEN qn = fn THEN 1.0
             -- every word of a multi-word query appears in the name ("Noble Wellness" -> "Noble Wellness Center")
             WHEN size(split(qn, ' ')) >= 2
                  AND forall(split(qn, ' '), t -> array_contains(split(fn, ' '), t)) THEN 0.9
             -- small typos: normalized edit-distance similarity
             ELSE 1.0 - levenshtein(qn, fn) / greatest(length(qn), length(fn))
           END AS match_score
    FROM scored
  ),
  matches AS (
    SELECT * FROM verified WHERE match_score >= 0.85
  ),
  best AS (
    -- If there are exact name matches, return only those; otherwise the top fuzzy matches.
    SELECT * FROM matches
    WHERE match_score = 1.0 OR (SELECT max(match_score) FROM matches) < 1.0
    ORDER BY match_score DESC, facility_id
    LIMIT 5
  )
  SELECT 'FOUND', CAST(NULL AS STRING), facility_id, facility_name, facility_type,
         full_address, city, state, postal_code, CAST(match_score AS DOUBLE)
  FROM best
  UNION ALL
  SELECT 'NOT_AVAILABLE',
         concat('Facility ''', search_name, '''',
                CASE WHEN concat_ws(', ', nullif(nullif(trim(search_city), ''), 'NULL'),
                                          nullif(nullif(trim(search_state), ''), 'NULL')) <> ''
                     THEN concat(' in ', concat_ws(', ', nullif(nullif(trim(search_city), ''), 'NULL'),
                                                         nullif(nullif(trim(search_state), ''), 'NULL')))
                     ELSE '' END,
                ' is not available.'),
         NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL
  WHERE NOT EXISTS (SELECT 1 FROM matches);
