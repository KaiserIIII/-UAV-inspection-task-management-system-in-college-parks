# Campus UAV Inspection Manager

[简体中文](README_zh.md)

A Flask application for coordinating campus drone inspections, from equipment allocation and task scheduling to abnormality tracking and repair review. The database layer targets GaussDB/openGauss and PostgreSQL-compatible environments.

## Features

- Dashboard for scheduled tasks, available equipment, completed inspections, and unresolved abnormalities.
- Drone, battery, pilot, and inspection-area records.
- Scheduling checks for equipment availability, battery charge, pilot status, and overlapping assignments.
- Inspection results linked to abnormality and repair records.
- SQL schema, sample records, and verification queries.

## Run locally

From the repository root:

```bash
cd uav_inspection_gaussdb
python -m venv .venv
```

Activate the environment, then install dependencies:

```bash
python -m pip install -r requirements.txt
```

Create a local `.env`:

```dotenv
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=teaching
DB_USER=your_database_user
DB_PASSWORD=your_database_password
DB_SCHEMA=yy_uav
```

**Use an isolated, disposable database.** The schema script drops existing tables in `yy_uav` before rebuilding them. Ensure that the schema used in all three SQL files matches `DB_SCHEMA`. The application generates a fresh session key on startup unless you configure `FLASK_SECRET_KEY` in your local environment.

Run `sql/schema_gaussdb.sql`, then `sql/seed_gaussdb.sql` in the database. Use `sql/test_queries.sql` to inspect the initialized records.

```bash
python app.py
```

Open <http://127.0.0.1:5000>.

## Test the scheduler

Run `python -m unittest discover -s tests -v` from the repository root. The tests use in-memory SQLite and need no database credentials. They cover overlapping assignments, adjacent slots and reactivating tasks. They do not test database locking.

[Scheduling logic](uav_inspection_gaussdb/scheduling.py) locks the drone, battery and pilot in that order before checking active tasks. Use READ COMMITTED isolation. For concurrency testing, submit two overlapping bookings for the same battery from separate sessions on a disposable PostgreSQL or GaussDB instance and verify only one succeeds.

## Implementation

| Area | Implementation |
| --- | --- |
| Web application | Python, Flask, Jinja templates |
| Database access | psycopg2, python-dotenv |
| Data model | Equipment, personnel, tasks, inspection results, abnormalities, repairs |
| Scheduling rules | End after start; available drone and pilot; available battery with at least 30% charge; no overlapping active assignments for any drone, battery or pilot |

Application code is in [app.py](uav_inspection_gaussdb/app.py); database definitions are in [sql/](uav_inspection_gaussdb/sql/).

## Project status

This is a database application prototype. Production deployment requires password hashing, CSRF protection, authorization checks, a configured Flask secret, and a production server. Keep database credentials outside version control.

No project-wide license is currently specified.
