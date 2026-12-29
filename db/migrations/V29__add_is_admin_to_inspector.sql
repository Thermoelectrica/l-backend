-- Administrators manage users through the /admin API: create inspectors, reset passwords,
-- change access levels and grant access to plants.
--
-- A separate flag rather than a new lesiv.access_level value: access levels are strictly ordered,
-- so an ADMIN level would inherit every data permission. Managing users and working with plant
-- data are independent of each other.
--
-- Nobody is an administrator after this migration. Promote the first one by hand:
--   UPDATE lesiv.inspector SET is_admin = TRUE, server_modified_at = CURRENT_TIMESTAMP
--   WHERE username = '...';

ALTER TABLE lesiv.inspector
    ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN lesiv.inspector.is_admin IS
    'Administrator: may manage users through the /admin API. Independent of access_level.';
