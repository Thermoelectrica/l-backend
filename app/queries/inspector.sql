-- name: get_all_inspectors(modified_since)
-- Get all inspectors (without password_hash for security)
-- :modified_since defaults to 1790-01-01 - only return inspectors modified after that timestamp
SELECT
    id,
    full_name,
    username,
    access_level,
    is_internal,
    is_admin,
    is_deleted,
    server_modified_at
FROM lesiv.inspector
WHERE server_modified_at > :modified_since
ORDER BY server_modified_at;

-- name: get_by_id(id)^
SELECT
    id,
    full_name,
    username,
    access_level,
    is_internal,
    is_admin,
    is_deleted,
    server_modified_at
FROM lesiv.inspector
WHERE id = :id;

-- name: create_inspector(full_name, username, password_hash, access_level, is_internal, is_admin)<!
-- Create an inspector. The password is hashed by the application.
INSERT INTO lesiv.inspector (full_name, username, password_hash, access_level, is_internal, is_admin)
VALUES (:full_name, :username, :password_hash, :access_level, :is_internal, :is_admin)
RETURNING id, full_name, username, access_level, is_internal, is_admin, is_deleted, server_modified_at;

-- name: update_inspector(id, full_name, access_level, is_internal, is_admin, is_deleted)<!
-- Update everything an administrator can edit (username and password are not among them)
UPDATE lesiv.inspector
SET full_name = :full_name,
    access_level = :access_level,
    is_internal = :is_internal,
    is_admin = :is_admin,
    is_deleted = :is_deleted,
    server_modified_at = CURRENT_TIMESTAMP
WHERE id = :id
RETURNING id, full_name, username, access_level, is_internal, is_admin, is_deleted, server_modified_at;

-- name: reset_inspector_password(id, password_hash)!
-- Set a new password without checking the old one (reset by an administrator)
UPDATE lesiv.inspector
SET password_hash = :password_hash, server_modified_at = CURRENT_TIMESTAMP
WHERE id = :id;

-- name: lock_active_admins()
-- Lock the rows of all active administrators until the end of the transaction, so that
-- concurrent requests cannot remove the last two administrators at the same time.
-- ORDER BY keeps the locking order stable and avoids deadlocks.
SELECT id
FROM lesiv.inspector
WHERE is_admin AND NOT is_deleted
ORDER BY id
FOR NO KEY UPDATE;

-- name: get_inspector_for_update(id)^
-- Get an inspector and lock the row until the end of the transaction
SELECT id, full_name, username, access_level, is_internal, is_admin, is_deleted, server_modified_at
FROM lesiv.inspector
WHERE id = :id
FOR NO KEY UPDATE;
