-- Aqua and dust indicators. API contract: docs/indicator/api-contract.md.
--
-- indicator                       - one physical indicator installed on one piece of equipment.
-- indicator_inspection            - one check of an indicator. A separate aggregate, so that two offline
--                                   users checking the same indicator do not conflict.
-- indicator_inspection_image_link - links between a check and images, analogous to iesk_inspection_image_link.
--
-- What is installed now is not stored. For each equipment and type it is the non-deleted indicator with the
-- latest installed_at (ties: by id), unless that indicator has removed_at. A replaced indicator is not updated:
-- its service ends at its own removed_at or at the installed_at of the next one, whichever is earlier.
--
-- No unique constraints on purpose. Two devices that work offline can legitimately install an indicator
-- in the same place, and a constraint would turn the second sync into an HTTP 400.

-- Mirrored by app.models.indicator.IndicatorType
CREATE TYPE lesiv.indicator_type AS ENUM ('AQUA', 'DUST');

-- ============================================================================
-- Indicator Aggregate
-- ============================================================================

CREATE TABLE lesiv.indicator (
    id UUID PRIMARY KEY,
    equipment_id UUID NOT NULL,  -- Reference to equipment (no FK between aggregates)
    indicator_type lesiv.indicator_type NOT NULL,
    qr_code TEXT NOT NULL,
    installed_at TIMESTAMPTZ NOT NULL,  -- Device time
    installed_by_inspector_id INTEGER NOT NULL,
    -- Set when the indicator is removed without a replacement or moved. Not compared with installed_at:
    -- the two may come from devices whose clocks differ.
    removed_at TIMESTAMPTZ,
    removed_by_inspector_id INTEGER,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,  -- Linked by mistake
    server_modified_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_indicator_installed_by_inspector
        FOREIGN KEY (installed_by_inspector_id) REFERENCES lesiv.inspector(id),
    CONSTRAINT fk_indicator_removed_by_inspector
        FOREIGN KEY (removed_by_inspector_id) REFERENCES lesiv.inspector(id),
    CONSTRAINT chk_indicator_removed CHECK ((removed_at IS NULL) = (removed_by_inspector_id IS NULL))
);

CREATE INDEX idx_indicator_equipment ON lesiv.indicator(equipment_id);
CREATE INDEX idx_indicator_server_modified_at ON lesiv.indicator(server_modified_at);

COMMENT ON COLUMN lesiv.indicator.qr_code IS
    'QR code of the indicator itself. The place it is installed in has its own codes: equipment.aqua_qr_code etc.';

-- ============================================================================
-- Indicator Inspection Aggregate
-- ============================================================================

CREATE TABLE lesiv.indicator_inspection (
    id UUID PRIMARY KEY,
    indicator_id UUID NOT NULL,  -- Reference to indicator (no FK between aggregates)
    inspector_id INTEGER NOT NULL,
    inspected_at TIMESTAMPTZ NOT NULL,  -- Device time
    -- The reading: exactly one of the two, matching the indicator type (the type is checked by the app)
    is_triggered BOOLEAN,  -- AQUA
    dust_percent INTEGER,  -- DUST
    comment TEXT,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    server_modified_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_indicator_inspection_inspector
        FOREIGN KEY (inspector_id) REFERENCES lesiv.inspector(id),
    CONSTRAINT chk_indicator_inspection_reading CHECK (num_nonnulls(is_triggered, dust_percent) = 1),
    CONSTRAINT chk_indicator_inspection_dust_percent CHECK (dust_percent BETWEEN 0 AND 100)
);

CREATE INDEX idx_indicator_inspection_indicator ON lesiv.indicator_inspection(indicator_id);
CREATE INDEX idx_indicator_inspection_server_modified_at ON lesiv.indicator_inspection(server_modified_at);

-- Link table (child of indicator_inspection), same layout as iesk_inspection_image_link. Logical deletion.
CREATE TABLE lesiv.indicator_inspection_image_link (
    image_id UUID NOT NULL,  -- Reference to image (no FK between aggregates)
    indicator_inspection_id UUID NOT NULL,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (image_id, indicator_inspection_id),
    CONSTRAINT fk_indicator_inspection_image_link_indicator_inspection
        FOREIGN KEY (indicator_inspection_id) REFERENCES lesiv.indicator_inspection(id)
);

CREATE INDEX idx_indicator_inspection_image_link_indicator_inspection
    ON lesiv.indicator_inspection_image_link(indicator_inspection_id);

-- ============================================================================
-- Equipment: V33 described these codes as codes of the indicator. They identify the place.
-- ============================================================================

COMMENT ON COLUMN lesiv.equipment.aqua_qr_code IS
    'QR code of the place for an aqua indicator. The indicator installed there has its own code: indicator.qr_code.';

COMMENT ON COLUMN lesiv.equipment.aqua_tag_code IS
    'Identifier of the physical tag of the place for an aqua indicator. Technology-neutral, like tag_code.';

COMMENT ON COLUMN lesiv.equipment.dust_qr_code IS
    'QR code of the place for a dust indicator. The indicator installed there has its own code: indicator.qr_code.';

COMMENT ON COLUMN lesiv.equipment.dust_tag_code IS
    'Identifier of the physical tag of the place for a dust indicator. Technology-neutral, like tag_code.';
