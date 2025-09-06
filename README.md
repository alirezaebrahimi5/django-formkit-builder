# django-formkit-builder — Full Documentation (v0.1.0)

A reusable Django app that provides a schema-driven **Form Builder** with **versioning** and **status tracking**, plus **analytics APIs** for ready-to-chart insights.

---

## 1) Overview

**Key features**

* **FormDefinition** with automatic version bumps on schema/title/description change.
* **FormResponse** to store submissions; built-in **status** field.
* **FormStatusTrack** to audit every status change and compute durations.
* **DRF endpoints** to create/list/activate form definitions, submit responses, update status.
* **Analytics endpoints** to power dashboards (timeseries, breakdowns, heatmaps, completion times, transitions, leaderboards).
* **Pluggable permissions** via settings; minimal coupling to your auth.

**Intended audience**: teams who need runtime-configurable forms with long-term change history and easy reporting.

---

## 2) Installation

```bash
pip install django djangorestframework
pip install django-formkit-builder  # (from PyPI) OR install local zip
# pip install /path/to/django-formkit-builder.zip
```

Add to Django settings:

```python
INSTALLED_APPS = [
    # ...
    "rest_framework",
    "formkit_builder",
]
```

Include URLs:

```python
from django.urls import path, include

urlpatterns = [
    # ...
    path("api/formkit/", include("formkit_builder.urls")),
]
```

Run migrations:

```bash
python manage.py makemigrations formkit_builder
python manage.py migrate
```

---

## 3) Settings

All optional, under the `FORMKIT` dict.

```python
FORMKIT = {
    # choices for your form families/types (value, label)
    "FORM_TYPES": [
        ("personal", "Personal"),
        ("couple", "Couple"),
        ("kid", "Kid"),
    ],

    # dotted path or a permission class: used by admin endpoints (definitions/analytics)
    "ADMIN_PERMISSION": "rest_framework.permissions.IsAdminUser",

    # submission endpoint permission (usually Authenticated)
    "SUBMIT_PERMISSION": "rest_framework.permissions.IsAuthenticated",
}
```

---

## 4) Data Model

### 4.1 FormDefinition

Fields: `id`, `name`, `version`, `title`, `description`, `schema(JSON)`, `is_active`.

* **Uniqueness**: (`name`, `version`).
* **Versioning rule**: on `save()`, if `schema` or `title` or `description` changed, it creates a **new row** with `version = old.version + 1`, sets previous to `is_active=False`, new becomes `is_active=True`.
* Helper: `FormDefinition.active_for(name)` → latest active by name.

### 4.2 FormResponse

Fields: `id`, `form(FK)`, `user(BigInt)`, `refer(BigInt, null)`, `submitted_at`, `updated_at`, `status(choices)`, `currency_type(choices)`, `payload(JSON)`.

* `STATUS` choices: `in_queue`, `suggested`, `introduction`, `need_to_complete`, `referred`, `done`, `canceled`.
* `CURRENCY` choices: `IRR`, `EUR`, `GBP`.
* On **status change** → creates `FormStatusTrack` row.
* Helpers: `is_for_user(user_pk)`, `has_refer()`.

### 4.3 FormStatusTrack

Fields: `id`, `form(FK->FormResponse)`, `previous_status`, `updated_status`, `previous_status_set_at`, `created_at`.

* Property: `change_status_duration` → `created_at - previous_status_set_at`.

**ERD (text)**

```
FormDefinition (1) ───< FormResponse (many)
FormResponse  (1) ───< FormStatusTrack (many)
```

---

## 5) Admin registration

The app registers all three models in Django admin with helpful list filters/search.

---

## 6) Permissions

* **Admin** endpoints (definitions + analytics): `FORMKIT.ADMIN_PERMISSION` (default `IsAdminUser`).
* **Submit** endpoint: `FORMKIT.SUBMIT_PERMISSION` (default `IsAuthenticated`).
* You can set these to any DRF-compatible permission class or dotted path.

---

## 7) API Reference

Base path: `/api/formkit/`

> All endpoints accept JSON; analytics are read-only (GET). Standard DRF error shapes are used for validation/auth failures.

### 7.1 Form Definitions

**Create**

```
POST /api/formkit/definitions/
{
  "name": "personal",
  "title": "فرم فردی (v1)",
  "description": "...",
  "schema": {"steps": [...]}
}
```

Response `201` (example):

```
{
  "id": 3,
  "name": "personal",
  "version": 1,
  "title": "فرم فردی (v1)",
  "description": "...",
  "schema": {...},
  "is_active": true
}
```

**List** (optionally by name)

```
GET /api/formkit/definitions/
GET /api/formkit/definitions/?name=personal
```

**Retrieve**

```
GET /api/formkit/definitions/{id}/
```

**Activate a version**

```
POST /api/formkit/definitions/{id}/activate/
→ {"ok": true, "id": <id>, "active_version": <int>}
```

**Report/replace form types** (in-memory echo; put stable types into settings)

```
POST /api/formkit/definitions/types/
{
  "form_types": [["personal","Personal"],["couple","Couple"]]
}
→ {"ok": true, "form_types": [[...]]}
```

### 7.2 Form Responses

**Submit against active definition**

```
POST /api/formkit/responses/submit/{form_name}/
{
  "refer": 42,
  "currency_type": "GBP",
  "payload": {"main_reason":"stress","age":29},
  "status": "in_queue"  # optional; defaults to in_queue
}
```

Response `201` (example):

```
{
  "id": 123,
  "form": 3,
  "form_name": "personal",
  "user": 1001,
  "refer": 42,
  "status": "in_queue",
  "currency_type": "GBP",
  "payload": {"main_reason":"stress","age":29},
  "submitted_at": "2025-09-06T11:20:00Z",
  "updated_at": "2025-09-06T11:20:00Z"
}
```

**List / Retrieve**

```
GET /api/formkit/responses/
GET /api/formkit/responses/{id}/
```

**Change status**

```
POST /api/formkit/responses/{id}/status/
{
  "status": "referred"
}
→ {"ok": true, "id": 123, "status": "referred"}
```

> Whenever status changes, a `FormStatusTrack` entry is created automatically.

### 7.3 Analytics (chart-ready JSON)

All support filters: `?name=<form_name>&start=YYYY-MM-DD[THH:MM:SS]&end=...`

1. **Overview**

```
GET /api/formkit/analytics/overview/
→ {
  "total_submissions": 420,
  "by_status": [{"status":"in_queue","count":120}, ...],
  "by_form": [{"name":"personal","count":280}, ...]
}
```

2. **Submissions timeseries (daily)**

```
GET /api/formkit/analytics/submissions_timeseries/
→ [{"date":"2025-09-01","count":42}, ...]
```

3. **Status breakdown per day** (stacked area)

```
GET /api/formkit/analytics/status_breakdown/
→ [{"date":"2025-09-01","in_queue":5,"done":3,...}, ...]
```

4. **Status transitions** (avg hours between statuses)

```
GET /api/formkit/analytics/transitions/
→ [{"previous_status":"in_queue","updated_status":"referred","avg_hours":12.4}, ...]
```

5. **Completion time** (first submission → first `done`)

```
GET /api/formkit/analytics/completion_time/
→ {"count":N, "avg_hours":x, "p50":y, "p90":z, "series":[...hours...]}
```

6. **Hourly heatmap** (day-of-week × hour-of-day)

```
GET /api/formkit/analytics/hourly_heatmap/
→ [{"dow":0,"hour":14,"count":9}, ...]  # Sunday=0
```

7. **Forms leaderboard**

```
GET /api/formkit/analytics/forms_leaderboard/
→ [{"name":"personal","count":120}, ...]
```

---

## 8) Serialization & Validation

* `FormDefinitionCreateSerializer` — used on `POST /definitions/` (you own your schema structure; library treats it as JSON).
* `FormResponseSerializer` — returns submission with `form_name` for convenience.
* **Schema validation**: intentionally minimal, since schemas are domain-specific. You can add custom validators or dynamic serializers layered atop `schema`.

---

## 9) Versioning Behavior (Important)

* Updating an existing `FormDefinition` **with changes to** `schema`/`title`/`description` **creates a new row** and deactivates the old one.
* To change the active version manually: `POST /definitions/{id}/activate/`.
* Submissions always target the **current active** version for the given `name`.

---

## 10) Pagination, Filtering, Ordering

* Definition list: filter by `?name=`.
* Responses list: default DRF pagination (configure globally if desired). Add your own filters by subclassing the ViewSet.
* Analytics endpoints return complete series for the requested window; if you expect very long windows, consider adding date bucketing limits or background rollups.

---

## 11) Error Responses

* `400` validation errors (standard DRF format).
* `401/403` for authz failures.
* `404` when form or active version is not found.

---

## 12) Security & Permissions

* Keep analytics and definition management behind admin or staff-only permissions by configuring `FORMKIT.ADMIN_PERMISSION`.
* Submissions default to `IsAuthenticated`; you can relax for public forms by pointing to `AllowAny` (with appropriate rate limiting and spam protection on your side).

---

## 13) Performance Notes

* Add DB indexes: `submitted_at`, `(form_id, submitted_at)`, and optionally `status` if you filter heavily.
* For very large datasets, consider periodic rollups (daily materialized stats). The current analytics run directly via ORM aggregations.
* Postgres recommended.

---

## 14) Extensibility

**Signals / Hooks (suggested patterns)**

* Create Django signals like `formkit_response_submitted` and `formkit_status_changed` if you need side-effects (email, webhooks).
* Add custom validators: override or extend the submit action to validate `payload` against your schema.
* Plug your own serializers/permissions by subclassing the ViewSets and re-routing URLs.

**Dynamic Stepper Support**

* If your schema defines steps/fields, build a dynamic serializer on top of `FormDefinition.schema` and plug it into `submit()`.
* For partial-step saves, add a `PATCH /responses/{id}/payload/` and track progress in a separate model or cache.

---

## 15) Example Requests

### cURL — Create definition

```bash
curl -X POST http://localhost:8000/api/formkit/definitions/ \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer <token>' \
  -d '{
    "name": "personal",
    "title": "Personal Form v1",
    "description": "...",
    "schema": {"steps": [{"title":"S1","fields":[{"name":"age","type":"int"}]}]}
  }'
```

### cURL — Submit response

```bash
curl -X POST http://localhost:8000/api/formkit/responses/submit/personal/ \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer <token>' \
  -d '{
    "payload": {"age": 29},
    "currency_type": "GBP",
    "refer": 42
  }'
```

### cURL — Change status

```bash
curl -X POST http://localhost:8000/api/formkit/responses/123/status/ \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer <token>' \
  -d '{"status": "referred"}'
```

### cURL — Analytics timeseries

```bash
curl -X GET 'http://localhost:8000/api/formkit/analytics/submissions_timeseries/?name=personal&start=2025-09-01&end=2025-09-06' \
  -H 'Authorization: Bearer <token>'
```

---

## 16) Testing

* Add DRF API tests for each endpoint. Suggested factories:

  * `FormDefinitionFactory(name="personal", version=1, is_active=True)`
  * `FormResponseFactory(form=..., status="in_queue", submitted_at=...)`
* For analytics tests, seed known timestamps and assert exact counts per bucket.

---

## 17) Changelog

**v0.1.0**

* Initial release with definitions, responses, status tracking, and analytics suite.

---

## 18) License

MIT

---

## 19) Roadmap

* Progressive step submissions (partial payload saves) with cache-backed progress.
* Signals (`response_submitted`, `status_changed`).
* Management commands for schema import/export.
* Optional materialized daily stats.
* Built-in schema-driven serializer/validator generator.

---

## 20) Source Layout

```
formkit_builder/
  __init__.py
  apps.py
  models.py
  admin.py
  utils.py
  serializers.py
  views.py
  urls.py
pyproject.toml
README.md
LICENSE
```

**Tip**: You can copy this documentation into your project wiki or publish it to ReadTheDocs with Sphinx/Markdown converters.
