-- name: get_by_id(id)^
-- Get plant by ID
-- extensions are the enabled lesiv.plant_extension flags (read-only for clients)
-- checklist_template_ids are the assigned templates that are not retired (read-only for clients)
SELECT p.id, p.name, p.claimed_by_device_id, p.claimed_by_user_id, p.claimed_at, p.is_deleted, p.server_modified_at,
    p.created_by_user_id,
    ARRAY(
        SELECT pe.extension_type::text FROM lesiv.plant_extension pe WHERE pe.plant_id = p.id ORDER BY pe.extension_type
    ) AS extensions,
    ARRAY(
        SELECT pct.checklist_template_id
        FROM lesiv.plant_checklist_template pct
        JOIN lesiv.checklist_template ct ON ct.id = pct.checklist_template_id
        WHERE pct.plant_id = p.id AND NOT ct.is_deleted
        ORDER BY pct.checklist_template_id
    ) AS checklist_template_ids
FROM lesiv.plant p
WHERE p.id = :id;

-- name: lock_plant(id)^
-- Lock the plant row until the end of the transaction
SELECT id
FROM lesiv.plant
WHERE id = :id
FOR NO KEY UPDATE;

-- name: get_by_id_with_username(id)^
-- Get plant by ID with username of user who claimed it
SELECT p.id, p.name, p.claimed_by_device_id, p.claimed_by_user_id, p.claimed_at, p.is_deleted, p.server_modified_at,
    i.username as claimed_by_username
FROM lesiv.plant p
    LEFT JOIN lesiv.inspector i ON p.claimed_by_user_id = i.id
WHERE p.id = :id;

-- name: get_facilities(plant_id)
-- Get facilities for a plant
SELECT id, name, facility_template_id, is_deleted
FROM lesiv.facility
WHERE plant_id = :plant_id
ORDER BY name;

-- name: get_sticker_type_ids(plant_id)
-- Get sticker types explicitly permitted for a plant. No rows means unrestricted.
SELECT sticker_type_id
FROM lesiv.plant_sticker_type
WHERE plant_id = :plant_id
ORDER BY sticker_type_id;

-- name: get_facility_ids(plant_id)
-- Get facility IDs for a plant
SELECT id
FROM lesiv.facility
WHERE plant_id = :plant_id;

-- name: get_equipment_ids_by_facility(facility_id)
-- Get equipment IDs for a facility
SELECT id
FROM lesiv.equipment
WHERE facility_id = :facility_id AND is_deleted = false;

-- name: get_facility_plant_id(facility_id)^
-- Get the plant_id for a facility (to check ownership)
SELECT plant_id
FROM lesiv.facility
WHERE id = :facility_id;

-- name: get_all_plants(modified_since)
-- Get all plants (lightweight list)
-- :modified_since defaults to 1790-01-01 - only return plants modified after that timestamp
-- extensions are the enabled lesiv.plant_extension flags (read-only for clients)
-- checklist_template_ids are the assigned templates that are not retired (read-only for clients)
SELECT p.id, p.name, p.is_deleted, p.claimed_by_device_id, p.claimed_by_user_id, p.claimed_at, p.server_modified_at,
    p.created_by_user_id,
    ARRAY(
        SELECT pe.extension_type::text FROM lesiv.plant_extension pe WHERE pe.plant_id = p.id ORDER BY pe.extension_type
    ) AS extensions,
    ARRAY(
        SELECT pct.checklist_template_id
        FROM lesiv.plant_checklist_template pct
        JOIN lesiv.checklist_template ct ON ct.id = pct.checklist_template_id
        WHERE pct.plant_id = p.id AND NOT ct.is_deleted
        ORDER BY pct.checklist_template_id
    ) AS checklist_template_ids
FROM lesiv.plant p
WHERE p.server_modified_at > :modified_since
ORDER BY p.server_modified_at;

-- name: upsert_plant(id, name, is_deleted, server_modified_at, created_by_user_id)!
-- Insert or update plant (claim fields are managed separately via claim/release endpoints)
-- created_by_user_id is intentionally absent from DO UPDATE: it is set once on
-- creation and never changed afterwards.
INSERT INTO lesiv.plant (id, name, is_deleted, server_modified_at, created_by_user_id)
VALUES (:id, :name, :is_deleted, :server_modified_at, :created_by_user_id)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    is_deleted = EXCLUDED.is_deleted,
    server_modified_at = EXCLUDED.server_modified_at;

-- name: upsert_facility(id, plant_id, name, facility_template_id, is_deleted)!
-- Insert or update facility
INSERT INTO lesiv.facility (id, plant_id, name, facility_template_id, is_deleted)
VALUES (:id, :plant_id, :name, :facility_template_id, :is_deleted)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    facility_template_id = EXCLUDED.facility_template_id,
    is_deleted = EXCLUDED.is_deleted;

-- name: upsert_plant_sticker_type(plant_id, sticker_type_id)!
-- Add an explicitly permitted sticker type for a plant.
INSERT INTO lesiv.plant_sticker_type (plant_id, sticker_type_id)
VALUES (:plant_id, :sticker_type_id)
ON CONFLICT (plant_id, sticker_type_id) DO NOTHING;

-- name: delete_plant_sticker_type(plant_id, sticker_type_id)!
-- Remove an explicitly permitted sticker type from a plant.
DELETE FROM lesiv.plant_sticker_type
WHERE plant_id = :plant_id AND sticker_type_id = :sticker_type_id;

-- name: delete_plant(id)!
-- Logically delete plant
UPDATE lesiv.plant
SET is_deleted = true
WHERE id = :id;

-- name: mark_facility_deleted(id)!
-- Mark facility as deleted (logical deletion)
UPDATE lesiv.facility
SET is_deleted = true
WHERE id = :id;

-- name: claim_plant(id, device_id, user_id, claimed_at, server_modified_at)!
-- Claim plant for editing (updates server_modified_at for sync)
UPDATE lesiv.plant
SET claimed_by_device_id = :device_id,
    claimed_by_user_id = :user_id,
    claimed_at = :claimed_at,
    server_modified_at = :server_modified_at
WHERE id = :id;

-- name: release_plant(id, server_modified_at)!
-- Release plant (updates server_modified_at for sync)
UPDATE lesiv.plant
SET claimed_by_device_id = NULL,
    claimed_by_user_id = NULL,
    claimed_at = NULL,
    server_modified_at = :server_modified_at
WHERE id = :id;
