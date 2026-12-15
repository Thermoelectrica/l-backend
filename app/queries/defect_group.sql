-- name: get_defect_group_input(inspection_step_id)^
-- Get inspection step fields needed to determine the defect group (category)
-- together with the defect type, equipment type and plant_id (for the access check)
SELECT
    s.id AS inspection_step_id,
    s.unit_name,
    s.defect_type_id,
    s.t_sticker,
    s.t_observed,
    s.t_environment,
    s.t_similar_unit,
    s.measured_current,
    s.nominal_current,
    s.is_attention_required,
    s.is_visual_defect,
    dt.short_name AS defect_type_short_name,
    dt.t_max,
    dt.t_excess,
    et.name AS equipment_type_name,
    f.plant_id
FROM lesiv.inspection_step s
JOIN lesiv.inspection i ON s.inspection_id = i.id
JOIN lesiv.equipment e ON i.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
LEFT JOIN lesiv.defect_type dt ON s.defect_type_id = dt.id
LEFT JOIN lesiv.equipment_type et ON e.equipment_type_id = et.id
WHERE s.id = :inspection_step_id
  AND s.is_deleted IS FALSE
  AND i.is_deleted IS FALSE;

-- name: get_defect_report_step_ids(plant_id, from_date)
-- Get IDs of not deleted DEFECT_REPORT steps of a plant (for the bulk defect group calculation)
-- :from_date defaults to 1790-01-01 - only return steps started at or after that timestamp
SELECT s.id
FROM lesiv.inspection_step s
JOIN lesiv.inspection i ON s.inspection_id = i.id
JOIN lesiv.equipment e ON i.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE f.plant_id = :plant_id
  AND s.step_type = 'DEFECT_REPORT'
  AND s.started_at >= :from_date
  AND s.is_deleted IS FALSE
  AND i.is_deleted IS FALSE
ORDER BY s.id;

-- name: get_defect_group_calculations_by_plant_id(plant_id, modified_since)
-- Get saved defect group calculations of a plant
-- :modified_since defaults to 1790-01-01 - only return calculations modified after that timestamp
SELECT id, inspection_step_id, plant_id, level, method, description, comment, triggered_rules, server_modified_at
FROM lesiv.defect_group_calculation
WHERE plant_id = :plant_id
  AND server_modified_at > :modified_since
ORDER BY server_modified_at, id;

-- name: upsert_defect_group_calculation(inspection_step_id, plant_id, level, method, description, comment, triggered_rules, server_modified_at)!
-- Insert or update the calculation of an inspection step
-- An unchanged result is not rewritten, so server_modified_at stays meaningful for modified_since
INSERT INTO lesiv.defect_group_calculation AS c (inspection_step_id, plant_id, level, method, description, comment,
                                                 triggered_rules, server_modified_at)
VALUES (:inspection_step_id, :plant_id, :level, :method, :description, :comment,
        :triggered_rules, :server_modified_at)
ON CONFLICT (inspection_step_id) DO UPDATE SET
    plant_id = EXCLUDED.plant_id,
    level = EXCLUDED.level,
    method = EXCLUDED.method,
    description = EXCLUDED.description,
    comment = EXCLUDED.comment,
    triggered_rules = EXCLUDED.triggered_rules,
    server_modified_at = EXCLUDED.server_modified_at
WHERE (c.plant_id, c.level, c.method, c.description, c.comment, c.triggered_rules)
    IS DISTINCT FROM
    (EXCLUDED.plant_id, EXCLUDED.level, EXCLUDED.method, EXCLUDED.description, EXCLUDED.comment,
     EXCLUDED.triggered_rules);
