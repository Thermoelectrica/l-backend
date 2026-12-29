-- Indicator aggregate queries (lesiv.indicator)

-- name: get_all_indicators(modified_since)
-- Get all indicators
-- plant_id is returned so the router can filter by accessible plants in one pass
-- :modified_since defaults to 1790-01-01 - only return indicators modified after that timestamp
SELECT ind.id, ind.equipment_id, ind.indicator_type, ind.qr_code, ind.installed_at, ind.installed_by_inspector_id,
       ind.removed_at, ind.removed_by_inspector_id, ind.is_deleted, ind.server_modified_at, f.plant_id
FROM lesiv.indicator ind
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE ind.server_modified_at > :modified_since
ORDER BY ind.server_modified_at;

-- name: get_by_id(id)^
-- Get indicator by ID
SELECT id, equipment_id, indicator_type, qr_code, installed_at, installed_by_inspector_id,
       removed_at, removed_by_inspector_id, is_deleted, server_modified_at
FROM lesiv.indicator
WHERE id = :id;

-- name: get_indicators_by_plant_id(plant_id, modified_since)
-- Get all indicators for plant, including removed, replaced and logically deleted ones
-- :modified_since defaults to 1790-01-01 - only return indicators modified after that timestamp
SELECT ind.id, ind.equipment_id, ind.indicator_type, ind.qr_code, ind.installed_at, ind.installed_by_inspector_id,
       ind.removed_at, ind.removed_by_inspector_id, ind.is_deleted, ind.server_modified_at
FROM lesiv.indicator ind
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE f.plant_id = :plant_id
  AND ind.server_modified_at > :modified_since
ORDER BY ind.server_modified_at;

-- name: get_indicators_by_equipment_id(equipment_id)
-- Get the indicator history of equipment, newest first. The order is the one that defines the current indicator.
SELECT id, equipment_id, indicator_type, qr_code, installed_at, installed_by_inspector_id,
       removed_at, removed_by_inspector_id, is_deleted, server_modified_at
FROM lesiv.indicator
WHERE equipment_id = :equipment_id
ORDER BY installed_at DESC, id DESC;

-- name: upsert_indicator(id, equipment_id, indicator_type, qr_code, installed_at, installed_by_inspector_id, removed_at, removed_by_inspector_id, is_deleted, server_modified_at)!
-- Insert or update indicator
-- equipment_id and indicator_type are intentionally absent from DO UPDATE: they never change.
INSERT INTO lesiv.indicator (id, equipment_id, indicator_type, qr_code, installed_at, installed_by_inspector_id,
                             removed_at, removed_by_inspector_id, is_deleted, server_modified_at)
VALUES (:id, :equipment_id, :indicator_type::lesiv.indicator_type, :qr_code, :installed_at,
        :installed_by_inspector_id, :removed_at, :removed_by_inspector_id, :is_deleted, :server_modified_at)
ON CONFLICT (id) DO UPDATE SET
    qr_code = EXCLUDED.qr_code,
    installed_at = EXCLUDED.installed_at,
    installed_by_inspector_id = EXCLUDED.installed_by_inspector_id,
    removed_at = EXCLUDED.removed_at,
    removed_by_inspector_id = EXCLUDED.removed_by_inspector_id,
    is_deleted = EXCLUDED.is_deleted,
    server_modified_at = EXCLUDED.server_modified_at;
