-- Checklist parameters: the CONDITION type instead of CHOICE. API contract: docs/checklist/api-contract.md.
--
-- CONDITION is a condition mark on the scale used by IESK inspections: 1 = normal, 2 = warning, 3 = danger.
-- The scale is the same for all parameters, so nothing has to be written in config.
--
-- PostgreSQL cannot remove a value from an enum, so the type is recreated. If a CHOICE parameter exists, the
-- migration fails and changes nothing: its options may mean something else, so it has to be converted by hand.

-- Refers to 'CHOICE'
ALTER TABLE lesiv.checklist_parameter DROP CONSTRAINT chk_checklist_parameter_options;

ALTER TYPE lesiv.checklist_value_type RENAME TO checklist_value_type_old;

-- Mirrored by app.models.checklist_template.ChecklistValueType. A new value needs its own migration
-- (ALTER TYPE ... ADD VALUE cannot be used in the transaction that adds it) and a new enum member.
CREATE TYPE lesiv.checklist_value_type AS ENUM ('CONDITION', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'TEXT');

ALTER TABLE lesiv.checklist_parameter
    ALTER COLUMN value_type TYPE lesiv.checklist_value_type
    USING value_type::text::lesiv.checklist_value_type;

DROP TYPE lesiv.checklist_value_type_old;
