-- name: get_all_checklist_templates(modified_since)
-- Get all checklist templates, including retired ones: old answers still need their labels
-- :modified_since defaults to 1790-01-01 - only return templates modified after that timestamp
SELECT id, name, equipment_type_id, is_deleted, server_modified_at
FROM lesiv.checklist_template
WHERE server_modified_at > :modified_since
ORDER BY server_modified_at, id;

-- name: get_all_checklist_template_items()
-- Get items of all checklist templates with their parameters
SELECT i.checklist_template_id, p.code, p.name, p.value_type, p.config, i.sort_order, i.is_required, i.is_deleted
FROM lesiv.checklist_template_item i
JOIN lesiv.checklist_parameter p ON p.id = i.checklist_parameter_id
ORDER BY i.checklist_template_id, i.sort_order, i.id;

-- name: get_by_id(id)^
-- Get checklist template by ID
SELECT id, name, equipment_type_id, is_deleted, server_modified_at
FROM lesiv.checklist_template
WHERE id = :id;

-- name: get_checklist_template_items(checklist_template_id)
-- Get items of a checklist template with their parameters
SELECT i.checklist_template_id, p.code, p.name, p.value_type, p.config, i.sort_order, i.is_required, i.is_deleted
FROM lesiv.checklist_template_item i
JOIN lesiv.checklist_parameter p ON p.id = i.checklist_parameter_id
WHERE i.checklist_template_id = :checklist_template_id
ORDER BY i.sort_order, i.id;
