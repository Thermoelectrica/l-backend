-- Indicator inspection aggregate queries
-- (root lesiv.indicator_inspection + links lesiv.indicator_inspection_image_link)

-- name: get_all_indicator_inspections(modified_since)
-- Get all indicator inspections (lightweight list)
-- plant_id is returned so the router can filter by accessible plants in one pass
-- :modified_since defaults to 1790-01-01 - only return inspections modified after that timestamp
SELECT ii.id, ii.indicator_id, ii.inspector_id, ii.inspected_at, ii.is_triggered, ii.dust_percent,
       ii.is_deleted, ii.server_modified_at, f.plant_id
FROM lesiv.indicator_inspection ii
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE ii.server_modified_at > :modified_since
ORDER BY ii.server_modified_at;

-- name: get_by_id(id)^
-- Get indicator inspection by ID
SELECT id, indicator_id, inspector_id, inspected_at, is_triggered, dust_percent, comment, is_deleted,
       server_modified_at
FROM lesiv.indicator_inspection
WHERE id = :id;

-- name: get_indicator_inspections_by_plant_id(plant_id, modified_since)
-- Get all indicator inspections for plant (full data for aggregates)
-- :modified_since defaults to 1790-01-01 - only return inspections modified after that timestamp
SELECT ii.id, ii.indicator_id, ii.inspector_id, ii.inspected_at, ii.is_triggered, ii.dust_percent, ii.comment,
       ii.is_deleted, ii.server_modified_at
FROM lesiv.indicator_inspection ii
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE f.plant_id = :plant_id
  AND ii.server_modified_at > :modified_since
ORDER BY ii.server_modified_at;

-- name: get_indicator_inspections_by_equipment_id(equipment_id)
-- Get the inspections of all indicators ever installed on equipment, newest first
SELECT ii.id, ii.indicator_id, ii.inspector_id, ii.inspected_at, ii.is_triggered, ii.dust_percent, ii.comment,
       ii.is_deleted, ii.server_modified_at
FROM lesiv.indicator_inspection ii
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
WHERE ind.equipment_id = :equipment_id
ORDER BY ii.inspected_at DESC, ii.id DESC;

-- name: get_indicator_inspection_image_links(indicator_inspection_id)
-- Get image links for indicator inspection (including logically deleted ones)
SELECT indicator_inspection_id, image_id, is_deleted
FROM lesiv.indicator_inspection_image_link
WHERE indicator_inspection_id = :indicator_inspection_id
ORDER BY image_id;

-- name: get_indicator_inspection_image_links_by_plant(plant_id, modified_since)
-- Get image links of the inspections returned by get_indicator_inspections_by_plant_id (same filter)
SELECT il.indicator_inspection_id, il.image_id, il.is_deleted
FROM lesiv.indicator_inspection_image_link il
JOIN lesiv.indicator_inspection ii ON il.indicator_inspection_id = ii.id
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
JOIN lesiv.equipment e ON ind.equipment_id = e.id
JOIN lesiv.facility f ON e.facility_id = f.id
WHERE f.plant_id = :plant_id
  AND ii.server_modified_at > :modified_since
ORDER BY il.indicator_inspection_id, il.image_id;

-- name: get_indicator_inspection_image_links_by_equipment(equipment_id)
-- Get image links of the inspections returned by get_indicator_inspections_by_equipment_id (same filter)
SELECT il.indicator_inspection_id, il.image_id, il.is_deleted
FROM lesiv.indicator_inspection_image_link il
JOIN lesiv.indicator_inspection ii ON il.indicator_inspection_id = ii.id
JOIN lesiv.indicator ind ON ii.indicator_id = ind.id
WHERE ind.equipment_id = :equipment_id
ORDER BY il.indicator_inspection_id, il.image_id;

-- name: upsert_indicator_inspection(id, indicator_id, inspector_id, inspected_at, is_triggered, dust_percent, comment, is_deleted, server_modified_at)!
-- Insert or update indicator inspection
-- indicator_id is intentionally absent from DO UPDATE: it never changes.
INSERT INTO lesiv.indicator_inspection (id, indicator_id, inspector_id, inspected_at, is_triggered, dust_percent,
                                        comment, is_deleted, server_modified_at)
VALUES (:id, :indicator_id, :inspector_id, :inspected_at, :is_triggered, :dust_percent,
        :comment, :is_deleted, :server_modified_at)
ON CONFLICT (id) DO UPDATE SET
    inspector_id = EXCLUDED.inspector_id,
    inspected_at = EXCLUDED.inspected_at,
    is_triggered = EXCLUDED.is_triggered,
    dust_percent = EXCLUDED.dust_percent,
    comment = EXCLUDED.comment,
    is_deleted = EXCLUDED.is_deleted,
    server_modified_at = EXCLUDED.server_modified_at;

-- name: upsert_indicator_inspection_image_link(image_id, indicator_inspection_id, is_deleted)!
-- Insert or update indicator inspection image link
INSERT INTO lesiv.indicator_inspection_image_link (image_id, indicator_inspection_id, is_deleted)
VALUES (:image_id, :indicator_inspection_id, :is_deleted)
ON CONFLICT (image_id, indicator_inspection_id) DO UPDATE SET
    is_deleted = EXCLUDED.is_deleted;

-- name: mark_indicator_inspection_image_link_deleted(image_id, indicator_inspection_id)!
-- Mark indicator inspection image link as deleted (logical deletion)
UPDATE lesiv.indicator_inspection_image_link
SET is_deleted = true
WHERE image_id = :image_id AND indicator_inspection_id = :indicator_inspection_id;
