-- Visual defect flag of an inspection step (task #80): the defect was detected visually.
-- NOT NULL DEFAULT FALSE: clients that predate the field do not send it, existing rows get FALSE.
ALTER TABLE lesiv.inspection_step ADD COLUMN is_visual_defect BOOLEAN NOT NULL DEFAULT FALSE;
