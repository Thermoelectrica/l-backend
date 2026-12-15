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
