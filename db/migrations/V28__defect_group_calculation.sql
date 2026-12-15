-- Saved defect group (category) calculations of inspection steps (task #83).
-- One row per inspection step: written by GET /defect_group and by app.cli.fill_defect_group_calculation,
-- read by GET /defect_group_calculation/by_plant_id/{plant_id}.

-- Mirrored by app.models.defect_group.DefectGroupMethod. A new value needs its own migration
-- (ALTER TYPE ... ADD VALUE cannot be used in the transaction that adds it) and a new enum member.
CREATE TYPE lesiv.defect_group_method AS ENUM ('PANEL_04', 'PANEL_6_35', 'MOTOR', 'OTHER');

CREATE TABLE lesiv.defect_group_calculation (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),  -- rows are created by the server, not by the clients
    inspection_step_id UUID NOT NULL,  -- Reference to inspection_step (no FK between aggregates)
    plant_id UUID NOT NULL,  -- Reference to plant (no FK between aggregates)
    level SMALLINT NOT NULL,
    method lesiv.defect_group_method NOT NULL,
    description TEXT NOT NULL,
    comment TEXT,
    triggered_rules JSONB NOT NULL DEFAULT '[]',  -- [{"code": "1.3.2", "description": "..."}, ...]
    -- Changes only when the calculation result changes, not on every recalculation
    server_modified_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_defect_group_calculation_step UNIQUE (inspection_step_id),
    CONSTRAINT chk_defect_group_calculation_level CHECK (level BETWEEN 1 AND 3)
);

CREATE INDEX idx_defect_group_calculation_plant ON lesiv.defect_group_calculation(plant_id);
