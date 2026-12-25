-- name: get_checklist_state_by_plant(plant_id)
-- Get the latest answer for every (equipment, parameter code) of a plant.
-- A null answer means "not checked this time" and never hides an earlier one.
-- The order is by step.started_at (device clock), not server_modified_at: an old inspection that was
-- synchronized or edited later must not win.
-- value is cast to text because drivers decode bare JSONB scalars differently (asyncpg returns the string
-- "NA" with quotes, psycopg2 without them).
SELECT DISTINCT ON (i.equipment_id, a.key)
       i.equipment_id,
       a.key AS code,
       a.value::text AS value_json,
       s.started_at AS assessed_at,
       c.checklist_template_id AS template_id,
       i.id AS inspection_id,
       s.id AS inspection_step_id
FROM lesiv.inspection_step_checklist c
JOIN lesiv.inspection_step s ON s.id = c.inspection_step_id
JOIN lesiv.inspection i ON i.id = s.inspection_id
JOIN lesiv.equipment e ON e.id = i.equipment_id
JOIN lesiv.facility f ON f.id = e.facility_id
CROSS JOIN LATERAL jsonb_each(c.answers) a
WHERE f.plant_id = :plant_id
  AND NOT i.is_deleted
  AND NOT s.is_deleted
  AND NOT e.is_deleted
  AND a.value <> 'null'::jsonb
ORDER BY i.equipment_id, a.key, s.started_at DESC, s.id;
