# Plan: configurable checklists in inspections

Status: backend implemented (rollout step 2), mobile not started. Mobile contract: [api-contract.md](api-contract.md).
Adds parameter sets configured per plant to ordinary inspections.

**IESK is out of scope.** `/iesk-inspection`, its tables, the `IESK` plant extension and `docs/iesk/` stay as they are:
no IESK template, no data migration.

## 1. Summary

- A **parameter** (`oil_level`, `locks`, ...) is defined once: code, label, type, allowed values.
- A **template** is an ordered set of parameters. Plants are assigned one or more templates.
- **Answers** are stored on a step of an ordinary inspection, so photos, comment and sync are reused.
- The **latest state** of a parameter is its newest non-null answer across all inspections of the equipment.

A new parameter set for a plant needs only SQL inserts: no migration, no backend or mobile release.

### Decided

Checklist inspections are saved with the existing flag `is_express = true`; there is no separate flag. Whether an
inspection has a checklist is visible from `steps[].checklist`.

Consequence: `equipment_detailed_view` does not filter by `is_express`, so these inspections **update
`last_inspection_date`**, like any express inspection.

Photos belong to the step, not to a specific parameter.

Templates are managed by hand-written SQL, the application only reads them.

## 2. Database

### 2.1 `V30__checklist.sql`: dictionaries

```sql
-- Mirrored by app.models.checklist_template.ChecklistValueType
CREATE TYPE lesiv.checklist_value_type AS ENUM ('CHOICE', 'INTEGER', 'DECIMAL', 'BOOLEAN', 'TEXT');

-- A parameter is shared by all templates: the same code always means the same thing on the same scale,
-- so answers given through different templates can be combined into the latest state.
CREATE TABLE lesiv.checklist_parameter (
    id SERIAL PRIMARY KEY,
    code TEXT NOT NULL,          -- key in inspection_step_checklist.answers, never changes
    name TEXT NOT NULL,          -- label shown to the user
    value_type lesiv.checklist_value_type NOT NULL,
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
    equipment_type_id INTEGER,   -- NULL = any equipment type (no FK between aggregates)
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
```

`config` by type:

| `value_type` | `config` | Answer |
|---|---|---|
| `CHOICE` | `{"options": [{"value": 1, "label": "..."}, {"value": "NA", "label": "..."}]}` | the `value` of an option |
| `INTEGER`, `DECIMAL` | `{"min": 0, "max": 120, "unit": "°C"}`, all keys optional | number |
| `BOOLEAN`, `TEXT` | `{}` | boolean / string |

### 2.2 `V30__checklist.sql`: answers

```sql
-- Mirrored by app.models.inspection.ChecklistInputBy
CREATE TYPE lesiv.checklist_input_by AS ENUM ('UI', 'QR', 'NFC');

-- Part of the Inspection aggregate, at most one row per step. No is_deleted: follows the step.
CREATE TABLE lesiv.inspection_step_checklist (
    inspection_step_id UUID PRIMARY KEY,
    checklist_template_id INTEGER NOT NULL,  -- no FK between aggregates
    answers JSONB NOT NULL DEFAULT '{}',     -- {"<parameter code>": value | null}
    input_by lesiv.checklist_input_by,
    CONSTRAINT fk_inspection_step_checklist_step
        FOREIGN KEY (inspection_step_id) REFERENCES lesiv.inspection_step(id),
    CONSTRAINT chk_inspection_step_checklist_answers CHECK (jsonb_typeof(answers) = 'object')
);
```

### 2.3 `R__permissions.sql`

- `USAGE` on both new types
- `SELECT` on `checklist_parameter`, `checklist_template`, `checklist_template_item`, `plant_checklist_template`
- `SELECT, INSERT, UPDATE` on `inspection_step_checklist`

### 2.4 Rules for editing dictionaries

1. A parameter's `code`, `value_type` and the meaning of its options never change. A different scale is a new parameter.
2. Labels can be corrected, options can be added, and `min`/`max` can be widened. Never remove an option or narrow a
   range: saved answers outside it would be rejected (400) when their inspection is edited again.
3. Items are removed from a template with `is_deleted = TRUE`, never physically.
4. Any change to a template, its items or their parameters must also set `server_modified_at = CURRENT_TIMESTAMP`
   on **every affected template**. Otherwise clients using `modified_since` will not receive it.

## 3. API

### 3.1 New: `GET /checklist-template/all?modified_since=`

Parameters are flattened into items, so the client does not need to know about `checklist_parameter`.
Retired templates and items are returned with `is_deleted: true`, because old answers still need their labels.

```json
{
  "items": [{
    "id": 1,
    "name": "Осмотр трансформатора",
    "equipment_type_id": null,
    "is_deleted": false,
    "server_modified_at": "2026-12-25T09:00:00Z",
    "items": [{
      "code": "oil_level",
      "name": "Уровень масла",
      "value_type": "CHOICE",
      "config": {"options": [{"value": 1, "label": "1"}, {"value": 2, "label": "2"}, {"value": 3, "label": "3"}]},
      "sort_order": 1,
      "is_required": false,
      "is_deleted": false
    }]
  }]
}
```

### 3.2 Changed: `/plant`

New read-only field `checklist_template_ids: int[]` (active templates only, sorted, `[]` if none), returned wherever
`extensions` is returned. Any value sent in `PUT /plant` is ignored.

As with `extensions`, mobile must take it from `GET /plant/all` without comparing `server_modified_at`: assignments
are made by SQL and do not change the plant's version.

### 3.3 Changed: `/inspection`

| Field | Type | In `PUT` |
|---|---|---|
| `steps[].checklist` | object \| null | missing or `null` = **keep the stored checklist** |

Mobile sends the existing `is_express: true` for checklist inspections. The server does not enforce it.

```json
{
  "id": "0b6f9a52-7f0e-4d6b-a2a5-6c5b1e7d9f01",
  "is_express": true,
  "steps": [{
    "id": "5d2c7c1e-4a53-4c0f-9a55-0c8f5f3f2a11",
    "step_type": "GENERAL_INSPECTION",
    "description": "Течь масла не обнаружена",
    "image_links": [{"image_id": "c3d2e1f0-2222-4a1b-9c8d-7e6f5a4b3c2d"}],
    "checklist": {
      "template_id": 1,
      "input_by": "QR",
      "answers": {"oil_level": 2, "locks": null}
    }
  }]
}
```

(Other required inspection and step fields are omitted.)

- "Missing = keep" protects answers from older apps that send the whole inspection without the new field.
- A checklist that is sent replaces the stored one completely. To clear the answers, send `"answers": {}`.
- No new `step_type`: older apps could fail on an unknown enum value.
- Versioning, 409 and `force` work as before. Answers are covered by the inspection's `server_modified_at`.

Validation of a checklist that is sent:

| Case | Result |
|---|---|
| Unknown `template_id`, or a code that is not in the template | 400 |
| Wrong value type, unknown option, number outside `min`/`max` | 400 |
| Answer is an object or array, unknown `input_by`, `template_id` outside the `INTEGER` range | 422 |
| Retired template or item | accepted |
| Template not assigned to the plant, or for another equipment type | accepted |
| Required answer missing | accepted, the client enforces it |

The accepted cases can occur legitimately when a device was offline. Rejecting them would leave the inspection stuck
on the device.

### 3.4 New: `GET /checklist-state/by_plant_id/{plant_id}`

Latest state for reports and web. Requires plant access. Returns a bare list, like other `by_plant_id` endpoints.

```json
[{
  "equipment_id": "9a1c4d2e-1111-4c3b-8d1e-5a6b7c8d9e0f",
  "code": "oil_level",
  "value": 2,
  "assessed_at": "2026-12-01T08:30:00Z",
  "template_id": 1,
  "inspection_id": "0b6f9a52-7f0e-4d6b-a2a5-6c5b1e7d9f01",
  "inspection_step_id": "5d2c7c1e-4a53-4c0f-9a55-0c8f5f3f2a11"
}]
```

```sql
-- name: get_checklist_state_by_plant(plant_id)
SELECT DISTINCT ON (i.equipment_id, a.key)
       i.equipment_id,
       a.key AS code,
       a.value::text AS value_json,
       s.started_at AS assessed_at,
       c.checklist_template_id AS template_id,
       i.id AS inspection_id,
       s.id AS inspection_step_id
FROM lesiv.inspection_step_checklist c
JOIN lesiv.inspection_step s ON s.id = c.inspection_step_id
JOIN lesiv.inspection i ON i.id = s.inspection_id
JOIN lesiv.equipment e ON e.id = i.equipment_id
JOIN lesiv.facility f ON f.id = e.facility_id
CROSS JOIN LATERAL jsonb_each(c.answers) a
WHERE f.plant_id = :plant_id
  AND NOT i.is_deleted AND NOT s.is_deleted AND NOT e.is_deleted
  AND a.value <> 'null'::jsonb
ORDER BY i.equipment_id, a.key, s.started_at DESC, s.id;
```

`value::text` is deliberate: for a bare JSON string asyncpg returns `"NA"` with quotes, while psycopg2 returns it
already decoded. Casting to text lets the repository always call `json.loads`.

Rules shared with mobile, which calculates the state locally to include unsynced inspections:

- `null` or a missing code means "not checked this time" and never clears an earlier answer.
- "Not applicable" must be an explicit option.
- The order is by `step.started_at` (device clock), not `server_modified_at`.

There is no `modified_since`: the result is derived, and deleting an inspection can bring back an older answer.

### 3.5 Unchanged

`/image`, `/equipment`, `/defect`, claim/release, `/iesk-inspection` and `plant.extensions`.

The latest state (§3.4) covers checklists only and does not include IESK marks.

## 4. Backend changes

| File | Change |
|---|---|
| `app/models/checklist_template.py`, `queries/checklist_template.sql`, `repositories/checklist_template.py`, `routers/checklist_template.py` | new, modelled on `equipment_type` |
| `app/models/checklist_state.py`, `queries/checklist_state.sql`, `repositories/checklist_state.py`, `routers/checklist_state.py` | new |
| `app/services/checklist_validator.py` | new: §3.3 checks, raises `ValueError` (→ 400) |
| `app/models/inspection.py` | `StepChecklist`, `ChecklistInputBy`, `InspectionStep.checklist`. Answer type: `bool \| int \| FiniteFloat \| str \| None` |
| `app/queries/inspection.sql` | `get_step_checklists`, `get_step_checklists_by_plant`, `upsert_step_checklist` |
| `app/repositories/inspection.py` | load checklists in one extra query; upsert only when `step.checklist is not None` |
| `app/routers/inspection.py` | call the validator inside the transaction, before `save` |
| `app/models/plant.py`, `app/queries/plant.sql` | `checklist_template_ids` in `Plant` and `PlantListItem` |
| `app/main.py` | register the routers |
| `stubs/aiosql/queries.pyi` | regenerate |
| `AGENTS.md` | document the entities |

### Existing issue: `force=true` on inspections

`OwnershipValidator.validate_inspection_ownership` returns 409 when the server has extra steps **even with
`force=true`**, although the endpoint documents that they are marked deleted. Tests miss this because the check is
skipped when authentication is off.

Checklists do not depend on this, so it can be fixed in a separate PR: skip the check when `force=true`. The fix
changes behaviour for existing apps: a forced save will start deleting steps added on another device. Agree it with
the mobile team first.

### Tests

- Templates: list, `modified_since`, retired items returned.
- Plant: `checklist_template_ids` in `by_id` and `all`, ignored in `PUT`.
- Inspection: every row of the §3.3 validation table; answers round-trip for each type; 409 on a stale version.
- **Old client:** `PUT` without `checklist` keeps the stored checklist.
- State: null falls back to an earlier answer; deleted inspection and step ignored; an older inspection synced later
  does not win; answers from two templates are combined; string option (`"NA"`).
- Access: no plant access → 403; `READ` cannot write.
- Existing `test_iesk_inspection.py` passes without changes.

## 5. Rollout

1. **Prepare:** agree [api-contract.md](api-contract.md) with mobile.
2. **Backend:** `V30`, API, tests. The dictionaries are empty, so nothing changes for current apps.
3. **Mobile:** form rendered from the template, tolerant of unknown `value_type`; local latest state; one full
   inspection download after the app update (contract §6.2). The form is offered when the plant has
   `checklist_template_ids`, independently of the `IESK` extension.
4. **Enable for a plant:** create the parameters and the template, then assign it. Example:
   ```sql
   BEGIN;

   INSERT INTO lesiv.checklist_parameter (code, name, value_type, config) VALUES
       ('oil_level', 'Уровень масла', 'CHOICE',
        '{"options": [{"value": 1, "label": "Норма"}, {"value": 2, "label": "Ниже нормы"}]}'),
       ('oil_temp', 'Температура масла', 'DECIMAL', '{"min": -50, "max": 150, "unit": "°C"}');

   WITH template AS (
       INSERT INTO lesiv.checklist_template (name) VALUES ('Осмотр трансформатора') RETURNING id
   ), items AS (
       INSERT INTO lesiv.checklist_template_item (checklist_template_id, checklist_parameter_id, sort_order)
       SELECT t.id, p.id, array_position(ARRAY['oil_level', 'oil_temp'], p.code)
       FROM template t
       JOIN lesiv.checklist_parameter p ON p.code IN ('oil_level', 'oil_temp')
   )
   INSERT INTO lesiv.plant_checklist_template (plant_id, checklist_template_id)
   SELECT '<plant_id>'::uuid, t.id FROM template t;

   COMMIT;
   ```

To switch a plant off, delete its row in `plant_checklist_template`: saved answers stay in the database.
