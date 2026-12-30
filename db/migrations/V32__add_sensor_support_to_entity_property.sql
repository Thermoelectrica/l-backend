-- Aqua and dust sensor support flags of a plant, facility or piece of equipment.
--
-- NOT NULL DEFAULT FALSE: existing rows get FALSE. Clients that predate the fields do not send them;
-- the app then keeps the stored values (see EntityPropertyRepository.save).

ALTER TABLE lesiv.entity_property
    ADD COLUMN is_aqua_sensor_supported BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN is_dust_sensor_supported BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN lesiv.entity_property.is_aqua_sensor_supported IS
    'Whether this entity supports aqua sensors.';

COMMENT ON COLUMN lesiv.entity_property.is_dust_sensor_supported IS
    'Whether this entity supports dust sensors.';
