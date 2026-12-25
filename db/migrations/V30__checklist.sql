-- Configurable checklists in inspections. API contract: docs/checklist/api-contract.md.
--
-- checklist_parameter       - dictionary of parameters shared by all templates: the same code always means
--                             the same thing on the same scale, so answers given through different templates
--                             can be combined into the latest state.
-- checklist_template        - dictionary of forms, checklist_template_item - parameters of a form.
-- plant_checklist_template  - templates assigned to a plant. Part of the Plant aggregate. Exposed to clients
--                             as plant.checklist_template_ids.
-- inspection_step_checklist - answers. Part of the Inspection aggregate.
--
-- The dictionaries and the assignments are managed by hand-written SQL, the app only reads them.
-- Rules for editing them: docs/checklist/plan.md, 2.4.

-- ============================================================================
-- Dictionaries
-- ============================================================================

-- Mirrored by app.models.checklist_template.ChecklistValueType. A new value needs its own migration
-- (ALTER TYPE ... ADD VALUE cannot be used in the transaction that adds it) and a new enum member.
CREATE TYPE lesiv.checklist_value_type AS ENUM ('CHOICE', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'TEXT');

CREATE TABLE lesiv.checklist_parameter (
    id SERIAL PRIMARY KEY,
    code TEXT NOT NULL,  -- key in inspection_step_checklist.answers, never changes
    name TEXT NOT NULL,  -- label shown to the user
    value_type lesiv.checklist_value_type NOT NULL,
    -- CHOICE: {"options": [{"value": 1, "label": "..."}, ...]}
    -- INTEGER, DECIMAL: {"min": 0, "max": 120, "unit": "..."}, all keys are optional
    config JSONB NOT NULL DEFAULT '{}',
    CONSTRAINT uq_checklist_parameter_code UNIQUE (code),
    CONSTRAINT chk_checklist_parameter_code CHECK (code ~ '^[a-z][a-z0-9_]*$'),
    CONSTRAINT chk_checklist_parameter_config CHECK (jsonb_typeof(config) = 'object'),
    -- config is written by hand, so mistakes that would break the validation of answers are rejected here
    CONSTRAINT chk_checklist_parameter_options CHECK (
        value_type <> 'CHOICE'
        OR (
            COALESCE(jsonb_typeof(config -> 'options'), '') = 'array'
            AND NOT jsonb_path_exists(config, '$.options[*] ? (!exists(@.value))')
        )
    ),
    CONSTRAINT chk_checklist_parameter_range CHECK (
        COALESCE(jsonb_typeof(config -> 'min'), 'number') = 'number'
        AND COALESCE(jsonb_typeof(config -> 'max'), 'number') = 'number'
    )
);

CREATE TABLE lesiv.checklist_template (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    equipment_type_id INTEGER,  -- NULL = any equipment type (no FK between aggregates)
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    server_modified_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE lesiv.checklist_template_item (
    id SERIAL PRIMARY KEY,
    checklist_template_id INTEGER NOT NULL,
    checklist_parameter_id INTEGER NOT NULL,
    sort_order INTEGER NOT NULL,
    is_required BOOLEAN NOT NULL DEFAULT FALSE,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_checklist_template_item UNIQUE (checklist_template_id, checklist_parameter_id),
    CONSTRAINT fk_checklist_template_item_template
        FOREIGN KEY (checklist_template_id) REFERENCES lesiv.checklist_template(id),
    CONSTRAINT fk_checklist_template_item_parameter
        FOREIGN KEY (checklist_parameter_id) REFERENCES lesiv.checklist_parameter(id)
);

-- ============================================================================
-- Plant aggregate
-- ============================================================================

-- Same layout as plant_sticker_type. No rows = the plant has no checklists.
CREATE TABLE lesiv.plant_checklist_template (
    plant_id UUID NOT NULL,
    checklist_template_id INTEGER NOT NULL,
    PRIMARY KEY (plant_id, checklist_template_id),
    CONSTRAINT fk_plant_checklist_template_plant
        FOREIGN KEY (plant_id) REFERENCES lesiv.plant(id),
    CONSTRAINT fk_plant_checklist_template_template
        FOREIGN KEY (checklist_template_id) REFERENCES lesiv.checklist_template(id)
);

-- ============================================================================
-- Inspection aggregate
-- ============================================================================

-- Mirrored by app.models.inspection.ChecklistInputBy
CREATE TYPE lesiv.checklist_input_by AS ENUM ('UI', 'QR', 'NFC');

-- At most one checklist per step, so the step is the PK. No is_deleted: follows the step.
CREATE TABLE lesiv.inspection_step_checklist (
    inspection_step_id UUID PRIMARY KEY,
    checklist_template_id INTEGER NOT NULL,  -- Reference to checklist_template (no FK between aggregates)
    answers JSONB NOT NULL DEFAULT '{}',     -- {"<checklist_parameter.code>": value | null}
    input_by lesiv.checklist_input_by,
    CONSTRAINT fk_inspection_step_checklist_step
        FOREIGN KEY (inspection_step_id) REFERENCES lesiv.inspection_step(id),
    CONSTRAINT chk_inspection_step_checklist_answers CHECK (jsonb_typeof(answers) = 'object')
);
