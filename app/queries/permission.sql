-- Permission-related SQL queries

-- name: check_plant_access(inspector_id, plant_id)^
-- Check if inspector has access to a specific plant
SELECT EXISTS(
    SELECT 1 FROM lesiv.inspector_plant_access
    WHERE inspector_id = :inspector_id AND plant_id = :plant_id
) as has_access;

-- name: get_accessible_plants(inspector_id)
-- Get all plant IDs accessible to an inspector
SELECT plant_id
FROM lesiv.inspector_plant_access
WHERE inspector_id = :inspector_id;

-- name: get_plant_from_equipment(equipment_id)^
-- Get plant_id from equipment_id
SELECT f.plant_id
FROM lesiv.equipment e
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE e.id = :equipment_id;

-- name: get_plant_from_entity(entity_type, entity_id)^
-- Get plant_id from an (entity_type, entity_id) pair, where entity_type is 'plant', 'facility'
-- or 'equipment'. The plant row resolves to itself.
SELECT p.id AS plant_id
FROM lesiv.plant p
WHERE :entity_type = 'plant' AND p.id = :entity_id
UNION ALL
SELECT f.plant_id
FROM lesiv.facility f
WHERE :entity_type = 'facility' AND f.id = :entity_id
UNION ALL
SELECT f.plant_id
FROM lesiv.equipment e
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE :entity_type = 'equipment' AND e.id = :entity_id
LIMIT 1;

-- name: get_plant_from_inspection(inspection_id)^
-- Get plant_id from inspection_id
SELECT f.plant_id
FROM lesiv.inspection i
JOIN lesiv.equipment e ON i.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE i.id = :inspection_id;

-- name: get_plant_from_iesk_inspection(iesk_inspection_id)^
-- Get plant_id from iesk_inspection_id
SELECT f.plant_id
FROM lesiv.iesk_inspection ii
JOIN lesiv.equipment e ON ii.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE ii.id = :iesk_inspection_id;

-- name: get_plant_from_indicator(indicator_id)^
-- Get plant_id from indicator_id
SELECT f.plant_id
FROM lesiv.indicator ind
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE ind.id = :indicator_id;

-- name: get_plant_from_indicator_inspection(indicator_inspection_id)^
-- Get plant_id from indicator_inspection_id
SELECT f.plant_id
FROM lesiv.indicator_inspection ii
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE ii.id = :indicator_inspection_id;

-- name: get_plant_from_defect(defect_id)^
-- Get plant_id from defect_id
SELECT f.plant_id
FROM lesiv.equipment_defect d
JOIN lesiv.equipment e ON d.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE d.id = :defect_id;

-- name: get_plant_from_image(image_id)^
-- Get plant_id from image_id
SELECT plant_id
FROM lesiv.image
WHERE id = :image_id;

-- name: get_plant_from_work_log(work_log_id)^
-- Get plant_id from work_log_id
SELECT plant_id
FROM lesiv.work_log
WHERE id = :work_log_id;

-- name: grant_plant_access(inspector_id, plant_id)!
-- Grant plant access to an inspector
INSERT INTO lesiv.inspector_plant_access (inspector_id, plant_id)
VALUES (:inspector_id, :plant_id)
ON CONFLICT (inspector_id, plant_id) DO NOTHING;

-- name: grant_plant_access_to_internal_inspectors(plant_id)!
-- Grant access to a plant for every active INTERNAL inspector with MODIFY or higher access level.
-- External inspectors are deliberately excluded: they are limited to a predefined list of plants
-- granted to them explicitly, so plants created later must not appear for them automatically.
INSERT INTO lesiv.inspector_plant_access (inspector_id, plant_id)
SELECT i.id, CAST(:plant_id AS uuid)
FROM lesiv.inspector i
WHERE i.access_level IN ('MODIFY', 'VERIFY') AND NOT i.is_deleted AND i.is_internal
ON CONFLICT (inspector_id, plant_id) DO NOTHING;

-- name: grant_all_plants_access(inspector_id)!
-- Grant an inspector access to every plant that is not deleted
INSERT INTO lesiv.inspector_plant_access (inspector_id, plant_id)
SELECT CAST(:inspector_id AS integer), p.id
FROM lesiv.plant p
WHERE NOT p.is_deleted
ON CONFLICT (inspector_id, plant_id) DO NOTHING;

-- name: revoke_plant_access(inspector_id, plant_id)!
-- Revoke plant access from an inspector
DELETE FROM lesiv.inspector_plant_access
WHERE inspector_id = :inspector_id AND plant_id = :plant_id;

-- name: get_plants_for_admin()
-- All plants regardless of access: an administrator picks from them what to grant
SELECT id, name, is_deleted
FROM lesiv.plant
ORDER BY name, id;

-- name: get_plants_of_inspector(inspector_id)
-- Plants an inspector has access to
SELECT p.id, p.name, p.is_deleted
FROM lesiv.inspector_plant_access ipa
JOIN lesiv.plant p ON p.id = ipa.plant_id
WHERE ipa.inspector_id = :inspector_id
ORDER BY p.name, p.id;

-- name: plant_exists(plant_id)^
SELECT EXISTS(SELECT 1 FROM lesiv.plant WHERE id = :plant_id) AS plant_exists;
