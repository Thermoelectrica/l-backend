-- Oil indicators: the support flag and the codes of the place. Same semantics as the aqua and dust columns
-- (V32__add_sensor_support_to_entity_property.sql, V33__add_sensor_codes_to_equipment.sql).
--
-- Clients that predate the fields do not send them; the app then keeps the stored values
-- (see EntityPropertyRepository.save and EquipmentRepository.save).

ALTER TABLE lesiv.entity_property
    ADD COLUMN is_oil_sensor_supported BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN lesiv.entity_property.is_oil_sensor_supported IS
    'Whether this entity supports oil sensors.';

ALTER TABLE lesiv.equipment
    ADD COLUMN oil_qr_code TEXT,
    ADD COLUMN oil_tag_code TEXT;

COMMENT ON COLUMN lesiv.equipment.oil_qr_code IS
    'QR code of the place for an oil indicator. The indicator installed there has its own code: indicator.qr_code.';

COMMENT ON COLUMN lesiv.equipment.oil_tag_code IS
    'Identifier of the physical tag of the place for an oil indicator. Technology-neutral, like tag_code.';

COMMENT ON COLUMN lesiv.indicator_inspection.is_triggered IS
    'Reading of AQUA and OIL indicators.';

COMMENT ON COLUMN lesiv.indicator_inspection.dust_percent IS
    'Reading of DUST indicators.';
