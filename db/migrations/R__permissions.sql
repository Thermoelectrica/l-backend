-- PostgreSQL Permissions Script
-- Grants minimal required permissions to l_app_role for the lesiv schema
-- Based on queries in app/queries folder
-- The role can then be granted to any user (l_app_user, dev users, etc.)

-- Grant usage on schema
GRANT USAGE ON SCHEMA lesiv TO l_app_role;

-- Grant usage on custom types
GRANT USAGE ON TYPE lesiv.log_entity_type TO l_app_role;
GRANT USAGE ON TYPE lesiv.log_operation TO l_app_role;
GRANT USAGE ON TYPE lesiv.defect_status TO l_app_role;
GRANT USAGE ON TYPE lesiv.inspection_status TO l_app_role;
GRANT USAGE ON TYPE lesiv.inspection_step_type TO l_app_role;
GRANT USAGE ON TYPE lesiv.defect_severity TO l_app_role;
GRANT USAGE ON TYPE lesiv.image_type TO l_app_role;
GRANT USAGE ON TYPE lesiv.step_status TO l_app_role;
-- Added in V6__access_levels.sql
GRANT USAGE ON TYPE lesiv.access_level TO l_app_role;
-- Added in V8__add_upload_status_to_image.sql
GRANT USAGE ON TYPE lesiv.image_upload_status TO l_app_role;
-- Added in V11_sticker_installation.sql
GRANT USAGE ON TYPE lesiv.sticker_event_kind TO l_app_role;
GRANT USAGE ON TYPE lesiv.sticker_color  TO l_app_role;
-- Added in V23__rename_equipment_properties_to_entity_property.sql
GRANT USAGE ON TYPE lesiv.entity_type TO l_app_role;
-- Added in V25__iesk_inspection.sql
GRANT USAGE ON TYPE lesiv.plant_extension_type TO l_app_role;
-- Added in V28__defect_group_calculation.sql
GRANT USAGE ON TYPE lesiv.defect_group_method TO l_app_role;
-- Added in V30__checklist.sql, checklist_value_type is recreated in V31__checklist_condition.sql
GRANT USAGE ON TYPE lesiv.checklist_value_type TO l_app_role;
GRANT USAGE ON TYPE lesiv.checklist_input_by TO l_app_role;
-- Added in V34__indicator.sql
GRANT USAGE ON TYPE lesiv.indicator_type TO l_app_role;

-- ============================================================================
-- Plant permissions
-- ============================================================================

-- inspector_plant_access: SELECT, INSERT (access is granted when a plant is created or by an administrator),
-- DELETE (access is revoked by an administrator)
GRANT SELECT, INSERT, DELETE ON lesiv.inspector_plant_access TO l_app_role;

-- ============================================================================
-- Inspector Aggregate
-- ============================================================================

-- inspector: SELECT (auth queries), INSERT (user creation by an administrator),
-- UPDATE (password change, user management)
GRANT SELECT, INSERT, UPDATE ON lesiv.inspector TO l_app_role;

-- tokens: SELECT, INSERT, UPDATE, DELETE (auth operations and cleanup)
GRANT SELECT, INSERT, UPDATE, DELETE ON lesiv.tokens TO l_app_role;

-- ============================================================================
-- StickerType Aggregate
-- ============================================================================

-- sticker_type: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.sticker_type TO l_app_role;

-- sticker_temp_range: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.sticker_temp_range TO l_app_role;

-- ============================================================================
-- Equipment Type Aggregate
-- ============================================================================

-- equipment_type: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.equipment_type TO l_app_role;

-- equipment_control_point_template: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.equipment_control_point_template TO l_app_role;

-- ============================================================================
-- Defect Type Aggregate
-- ============================================================================

-- defect_type: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.defect_type TO l_app_role;

-- ============================================================================
-- Inspection Schedule Aggregate
-- ============================================================================

-- inspection_schedule: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.inspection_schedule TO l_app_role;

-- ============================================================================
-- Facility Template Aggregate
-- ============================================================================

-- facility_template: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.facility_template TO l_app_role;

-- facility_template_equipment: SELECT only (read-only reference data)
GRANT SELECT ON lesiv.facility_template_equipment TO l_app_role;

-- ============================================================================
-- Log
-- ============================================================================

-- log: INSERT only (write-only audit log)
GRANT INSERT ON lesiv.log TO l_app_role;

-- Grant usage on log.id sequence for INSERT operations
GRANT USAGE ON SEQUENCE lesiv.log_id_seq TO l_app_role;

-- ============================================================================
-- Plant Aggregate
-- ============================================================================

-- plant: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.plant TO l_app_role;

-- facility: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.facility TO l_app_role;

-- plant_sticker_type: relation rows are synchronized by deleting and inserting
GRANT SELECT, INSERT, DELETE ON lesiv.plant_sticker_type TO l_app_role;

-- ============================================================================
-- Equipment Aggregate
-- ============================================================================

-- equipment: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.equipment TO l_app_role;

-- equipment_control_point: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.equipment_control_point TO l_app_role;

-- equipment_defect: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.equipment_defect TO l_app_role;

-- ============================================================================
-- Entity Property Aggregate
-- ============================================================================

-- entity_property: SELECT, INSERT, UPDATE
GRANT SELECT, INSERT, UPDATE ON lesiv.entity_property TO l_app_role;

-- ============================================================================
-- Inspection Aggregate
-- ============================================================================

-- inspection: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.inspection TO l_app_role;

-- inspection_step: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.inspection_step TO l_app_role;

-- inspection_image_link: SELECT, INSERT, UPDATE 
GRANT SELECT, INSERT, UPDATE ON lesiv.inspection_image_link TO l_app_role;

-- ============================================================================
-- IESK (V25__iesk_inspection.sql)
-- ============================================================================

-- plant_extension: SELECT only (managed by hand-written SQL, the app only reads the flags)
GRANT SELECT ON lesiv.plant_extension TO l_app_role;

-- iesk_inspection: SELECT, INSERT, UPDATE (logical deletion only)
GRANT SELECT, INSERT, UPDATE ON lesiv.iesk_inspection TO l_app_role;

-- iesk_inspection_image_link: SELECT, INSERT, UPDATE (logical deletion only)
GRANT SELECT, INSERT, UPDATE ON lesiv.iesk_inspection_image_link TO l_app_role;

-- ============================================================================
-- Aqua, dust and oil indicators (V34__indicator.sql)
-- ============================================================================

-- indicator: SELECT, INSERT, UPDATE (logical deletion only)
GRANT SELECT, INSERT, UPDATE ON lesiv.indicator TO l_app_role;

-- indicator_inspection: SELECT, INSERT, UPDATE (logical deletion only)
GRANT SELECT, INSERT, UPDATE ON lesiv.indicator_inspection TO l_app_role;

-- indicator_inspection_image_link: SELECT, INSERT, UPDATE (logical deletion only)
GRANT SELECT, INSERT, UPDATE ON lesiv.indicator_inspection_image_link TO l_app_role;

-- ============================================================================
-- Checklists (V30__checklist.sql)
-- ============================================================================

-- Dictionaries and assignments: SELECT only (managed by hand-written SQL)
GRANT SELECT ON lesiv.checklist_parameter TO l_app_role;
GRANT SELECT ON lesiv.checklist_template TO l_app_role;
GRANT SELECT ON lesiv.checklist_template_item TO l_app_role;
GRANT SELECT ON lesiv.plant_checklist_template TO l_app_role;

-- inspection_step_checklist: SELECT, INSERT, UPDATE (one row per inspection step, upserted)
GRANT SELECT, INSERT, UPDATE ON lesiv.inspection_step_checklist TO l_app_role;

-- ============================================================================
-- Image Aggregate
-- ============================================================================

-- image: SELECT, INSERT, UPDATE, DELETE (full CRUD including hard delete)
GRANT SELECT, INSERT, UPDATE, DELETE ON lesiv.image TO l_app_role;

-- ============================================================================
-- Work Log aggregate
-- ============================================================================

-- image: SELECT, INSERT, UPDATE, DELETE (full CRUD including hard delete)
GRANT SELECT, INSERT, UPDATE, DELETE ON lesiv.work_log TO l_app_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON lesiv.work_log_inspector TO l_app_role;

-- ============================================================================
-- Sticker Installation Aggregate
-- ============================================================================

-- sticker_installation: SELECT, INSERT, UPDATE
GRANT SELECT, INSERT, UPDATE ON lesiv.sticker_installation TO l_app_role;


-- ============================================================================
-- Plant Group Aggregate
-- ============================================================================

-- plant_group: SELECT, INSERT, UPDATE
GRANT SELECT, INSERT, UPDATE ON lesiv.plant_group TO l_app_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON lesiv.plant_group_membership TO l_app_role;

-- ============================================================================
-- Defect group calculation (V28__defect_group_calculation.sql)
-- ============================================================================

-- defect_group_calculation: SELECT, INSERT, UPDATE (one row per inspection step, upserted)
GRANT SELECT, INSERT, UPDATE ON lesiv.defect_group_calculation TO l_app_role;

-- ============================================================================
-- Views
-- ============================================================================

-- equipment_detailed_view: SELECT (read-only aggregated view, created in R__equipment_detailed_view.sql)
-- That script drops the view together with this grant, and Flyway re-runs this file only when its content
-- changes. So every change to the view must also change this file: update the line below.
-- Last view change: V36__add_oil_sensor_to_entity_property_and_equipment.sql
GRANT SELECT ON lesiv.equipment_detailed_view TO l_app_role;

-- ============================================================================
-- Functions
-- ============================================================================

-- create_inspector: used by admin scripts to create inspectors with hashed passwords
GRANT EXECUTE ON FUNCTION lesiv.create_inspector
(TEXT, TEXT, TEXT, lesiv.access_level, BOOLEAN, BOOLEAN) TO l_app_role;

-- change_password: called by the app for password change operations
GRANT EXECUTE ON FUNCTION lesiv.change_password
(TEXT, TEXT) TO l_app_role;

-- ============================================================================
-- Sequences
-- ============================================================================

-- Grant usage on sequences for SERIAL columns that need INSERT
GRANT USAGE ON SEQUENCE lesiv.inspector_id_seq TO l_app_role;
GRANT USAGE ON SEQUENCE lesiv.sticker_type_id_seq TO l_app_role;
GRANT USAGE ON SEQUENCE lesiv.sticker_temp_range_id_seq TO l_app_role;
GRANT USAGE ON SEQUENCE lesiv.equipment_type_id_seq TO l_app_role;
GRANT USAGE ON SEQUENCE lesiv.equipment_control_point_template_id_seq TO l_app_role;

-- Note: UUID-based tables (plant, facility, equipment, equipment_defect, 
-- inspection, inspection_step, image, tokens) don't need sequence permissions
