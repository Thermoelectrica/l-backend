-- QR and tag codes of the aqua and dust sensors attached to the equipment, set by the mobile app.
-- Same semantics as qr_code and tag_code, which identify the equipment itself: nullable, no unique
-- constraint (see V18__add_tag_code_to_equipment.sql).
--
-- Clients that predate the fields do not send them; the app then keeps the stored values
-- (see EquipmentRepository.save).

ALTER TABLE lesiv.equipment
    ADD COLUMN aqua_qr_code TEXT,
    ADD COLUMN aqua_tag_code TEXT,
    ADD COLUMN dust_qr_code TEXT,
    ADD COLUMN dust_tag_code TEXT;

COMMENT ON COLUMN lesiv.equipment.aqua_qr_code IS
    'QR code of the aqua sensor attached to the equipment.';

COMMENT ON COLUMN lesiv.equipment.aqua_tag_code IS
    'Identifier of the physical tag of the aqua sensor attached to the equipment. Technology-neutral, like tag_code.';

COMMENT ON COLUMN lesiv.equipment.dust_qr_code IS
    'QR code of the dust sensor attached to the equipment.';

COMMENT ON COLUMN lesiv.equipment.dust_tag_code IS
    'Identifier of the physical tag of the dust sensor attached to the equipment. Technology-neutral, like tag_code.';
