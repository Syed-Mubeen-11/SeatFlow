# SeatFlow — Event Booking Platform

> **Discover events. Reserve your place. Experience more.**

SeatFlow is a server-rendered Django and PostgreSQL event-booking platform for customers and event organisers. It combines event discovery, capacity management, temporary seat holds, idempotent booking confirmation, and concurrency-safe inventory updates in a responsive **Sunset Luxe** interface with light and dark themes.

The project was built in four phases: UI foundation, PostgreSQL backend, frontend/backend integration, and final testing/bug fixing. The current repository is a complete local implementation of those phases.

---

## Project Overview

SeatFlow supports two server-enforced roles:

- **Customers** discover events, place temporary seat holds, confirm bookings safely, and manage cancellations.
- **Organisers** create and manage their own events, set capacity, monitor availability, and review bookings and active holds.

Core reservation rules:

```text
Available Seats = Total Capacity
                - Active Held Seats
                - Confirmed Booked Seats
```

Expired and cancelled holds do not consume inventory. Confirmed and cancelled bookings are tracked separately. Inventory changes are protected with PostgreSQL transactions and row-level locks so concurrent requests cannot oversell an event.

### Current status

- Phases 1–4 are implemented in the repository.
- The full PostgreSQL-backed suite passes: **21 tests, OK** (latest verification during documentation: 211.910s).
- Django system check passes and no model changes are pending.
- The project is currently configured for **local development only**. See [Deployment Information](#deployment-information).

---

## Features

### Customer features

- Email-based registration, login, logout, and profile settings.
- Role-aware customer dashboard with live event, capacity, availability, hold, and booking statistics.
- Event discovery with keyword search, category filters, and date filters.
- Event detail page with cover image, organiser details, live availability, seat quantity selector, and hold actions.
- Temporary seat holds with a server-enforced TTL (default **120 seconds**).
- Live hold countdowns and dedicated **Active Holds** page.
- Booking confirmation using a client-supplied idempotency key.
- Repeated confirmation with the same key returns the original booking instead of creating a duplicate.
- **My Bookings** page with `ALL`, `HELD`, `CONFIRMED`, `EXPIRED`, and `CANCELLED` filters.
- Booking detail page restricted to the booking owner or the event organiser.
- Cancellation of active holds and eligible confirmed bookings, with immediate seat release.
- Recently viewed events tracked in the Django session.
- Clear success, warning, and error messages through Django messages and toast notifications.

### Organiser features

- Role-guarded event creation and management.
- Organisers can only view and manage events they own.
- Event creation/edit form with server-side validation.
- Capacity cannot be reduced below the number of seats already confirmed or actively held.
- Organiser dashboard with event count, total capacity, available seats, active held seats, confirmed seats, recent events, and recent bookings.
- Event management detail page with availability statistics, active holds, and bookings.
- Organiser booking overview across owned events with search and status filtering.

### Platform and UX features

- Sunset Luxe design tokens shared across the application.
- Light and dark themes with a toggle in the top navigation.
- Theme preference stored in `localStorage` and applied before page render to avoid a flash.
- Responsive sidebar and mobile navigation.
- Reusable template components: sidebar, header, stat cards, event cards, booking cards, status badges, form fields, buttons, empty states, confirm modal, and toasts.
- Local Bootstrap 5.3 and Lucide assets; no frontend build step or separate frontend server.
- Custom 403, 404, and 500 pages.
- Accessible labels, keyboard focus states, skip link, and status labels that do not rely on colour alone.

### Security and data-integrity features

- Custom email-authenticated user model with `CUSTOMER` and `ORGANISER` roles.
- Passwords stored using Django's password hashing.
- CSRF protection for state-changing requests.
- Server-side `@role_required` checks rather than UI-only restrictions.
- Role is intentionally excluded from the profile settings form to prevent privilege escalation.
- Hold and booking ownership validated in the service layer and views.
- Secrets and database credentials loaded from environment variables; `.env` is gitignored.
- PostgreSQL `transaction.atomic()` and `SELECT ... FOR UPDATE` row locks protect inventory.
- Composite uniqueness on `(customer, event, idempotency_key)` prevents duplicate bookings.
- Lazy expiry keeps availability correct even if the background expiry worker is not running.

---

## Technologies Used

| Layer | Technology | Usage |
|---|---|---|
| Language | Python 3.13 | Application runtime |
| Web framework | Django 5.2 | Routing, views, templates, ORM, authentication, admin |
| Database | PostgreSQL 18 (tested locally) | Persistent storage and row-level locking |
| Database driver | `psycopg` 3 (`psycopg[binary]`) | PostgreSQL connectivity |
| Configuration | `python-dotenv` | Loads `.env` into Django settings |
| Media | Pillow | Event image uploads and validation support |
| Templates | Django Templates | Server-rendered HTML |
| Styling | CSS3 custom properties, Bootstrap 5.3 | Sunset Luxe design system and responsive layout |
| Client behaviour | Vanilla JavaScript | Theme switching, navigation, countdowns, toasts, confirmations |
| Icons | Lucide | Interface icons |
| Typography | Inter | Brand and UI font |
| Testing | Django `TestCase` and `TransactionTestCase` | Service, integration, permission, and concurrency tests |

Dependencies are declared in `requirements.txt`:

```text
Django>=5.1,<6.0
psycopg[binary]>=3.2,<4.0
python-dotenv>=1.0,<2.0
Pillow>=11.0,<13.0
```

Bootstrap and Lucide are vendored under `frontend/static/vendor/`, so the application does not require npm, Node.js, or a frontend build pipeline.

---

## Architecture Overview

### Request flow

```text
Browser
  -> Django URLconf (backend/config/urls.py)
  -> App URLs (accounts, events, bookings, core)
  -> Django view (authentication, permissions, request/response handling)
  -> Service layer for inventory mutations (bookings/services.py)
  -> Django ORM models and PostgreSQL transaction
  -> Django template (frontend/templates)
  -> HTML + static CSS/JS
```

The frontend is server-rendered by Django. There is no separate frontend/backend server or SPA.

### Application responsibilities

| Django app | Responsibility |
|---|---|
| `accounts` | Custom email-authenticated `User`, registration/login forms, roles, profile settings, `@role_required` decorator |
| `events` | `Event` and category model, Explore page, event detail, availability JSON, organiser create/manage flows |
| `bookings` | `SeatHold`, `Booking`, transactional reservation services, customer booking views, organiser overview, `expire_holds` command |
| `core` | Home redirect, customer and organiser dashboards, custom error handlers, demo-data seed command |

Project-level configuration lives in `backend/config/`:

- `settings.py`: environment loading, apps, middleware, templates, database, static/media paths, authentication redirects, hold TTL.
- `urls.py`: root URL map, development media serving, custom 403/404/500 handlers.
- `wsgi.py` / `asgi.py`: deployment entry points.

### Data model

- **`User`** (`accounts.User`)
  - Extends `AbstractUser`, removes `username`, uses `email` as `USERNAME_FIELD`.
  - Stores `full_name`, `role`, `organization_name`, and `phone`.
  - Role choices: `CUSTOMER`, `ORGANISER`.
  - Superusers default to the `ORGANISER` role.

- **`Event`** (`events.Event`)
  - Belongs to an organiser.
  - Stores title, unique slug, description, category, date, start time, venue, capacity, optional image, and cover preset.
  - Capacity must be at least 1.
  - Indexed by date/time, category, and organiser/date.
  - Provides annotated seat counts and a consistent availability summary.

- **`SeatHold`** (`bookings.SeatHold`)
  - Belongs to a customer and event.
  - Stores a unique `HLD-XXXXXXXX` reference, seat count, expiry timestamp, and status.
  - Statuses: `ACTIVE`, `CONFIRMED`, `EXPIRED`, `CANCELLED`.
  - Indexed for event/status/expiry, customer/status/expiry, and status/expiry queries.
  - An overdue hold displays as expired even if its stored status has not yet been swept.

- **`Booking`** (`bookings.Booking`)
  - Belongs to a customer and event; optionally links to the originating hold.
  - Stores a unique `SF-XXXXXXXX` reference, seat count, status, idempotency key, and cancellation timestamp.
  - Statuses: `CONFIRMED`, `CANCELLED`.
  - Unique constraint: `(customer, event, idempotency_key)`.
  - Non-empty idempotency key and positive seat-count constraints.

### Reservation lifecycle

1. A customer requests a hold for an event and seat count.
2. The service locks the event row, lazily expires overdue holds, recalculates availability, and creates an `ACTIVE` hold with an expiry timestamp.
3. The customer may cancel the hold or confirm it before expiry.
4. Confirmation locks the event and hold, checks ownership, expiry, state, and capacity, then marks the hold `CONFIRMED` and creates one `Booking`.
5. Repeating confirmation with the same idempotency key returns the existing booking (`created=False`).
6. A customer may cancel an eligible confirmed booking for a current or future event. The booking becomes `CANCELLED` and its seats are released.
7. Overdue holds become `EXPIRED` through lazy checks and/or the `expire_holds` management command.

### Concurrency and consistency

- All inventory mutations use `transaction.atomic()`.
- `Event` rows are locked with `select_for_update()` before capacity checks and mutations.
- Holds and bookings are also locked where they are mutated.
- Lock ordering is consistent (`Event` before `SeatHold`/`Booking`) to reduce deadlock risk.
- Organiser capacity updates also lock the event row and expire stale holds before validation.
- The availability calculation excludes expired holds and cancelled records.
- Concurrency tests use real PostgreSQL connections and threads; SQLite is not accepted as evidence of concurrency safety.

### Presentation layer

- `frontend/templates/base.html` contains the application shell, theme bootstrap script, navigation, footer, toasts, and confirm modal.
- `frontend/templates/components/` contains reusable partials.
- `frontend/templates/` is organised by feature: `accounts/`, `dashboard/`, `events/`, `bookings/`, and `errors/`.
- `frontend/static/css/tokens.css` defines the Sunset Luxe palette and design tokens.
- Additional CSS is split into `base.css`, `layout.css`, `components.css`, `dashboard.css`, `events.css`, `bookings.css`, and `auth.css`.
- Static asset URLs use `?v=2` cache-busting for the shared stylesheets.
- `theme.js`, `navigation.js`, and `app.js` provide client-side behaviour.

### Management commands

| Command | Purpose |
|---|---|
| `seed_demo_data` | Seeds demo users, events, and reservations through `database/seeds/demo_seed.py` |
| `expire_holds` | Sweeps overdue `ACTIVE` holds to `EXPIRED` once |
| `expire_holds --loop --interval 30` | Runs a continuous expiry worker |

---

## Database Configuration

### Connection

SeatFlow uses PostgreSQL as the only supported database. Configuration is read from environment variables through `backend/config/settings.py`:

```python
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('DB_NAME', 'seatflow_db'),
        'USER': os.environ.get('DB_USER', 'postgres'),
        'PASSWORD': os.environ.get('DB_PASSWORD', ''),
        'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
        'PORT': os.environ.get('DB_PORT', '5432'),
    }
}
```

The project uses the custom user model `accounts.User`. Always run migrations after changing models, and do not switch the database to SQLite for concurrency verification.

### Database creation

`database/init_db.sql` creates the `seatflow_db` database if it does not already exist:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -f database/init_db.sql
```

If `psql` is on `PATH`, use:

```powershell
psql -U postgres -f database/init_db.sql
```

Alternatively, create the database manually:

```sql
CREATE DATABASE seatflow_db;
```

The application tables are created by Django migrations, not by the SQL script. See [`database/schema_overview.md`](database/schema_overview.md) for the database architecture summary.

### Tables, constraints, and indexes

| Table | Key rules |
|---|---|
| `accounts_user` | Unique email, role, profile fields |
| `events_event` | Capacity `>= 1`; unique slug; date/time, category, and organiser/date indexes |
| `bookings_seathold` | Seat count `>= 1`; unique reference; status/expiry indexes |
| `bookings_booking` | Seat count `>= 1`; non-empty idempotency key; unique `(customer, event, idempotency_key)` |

### Availability calculation

Availability is calculated server-side by `Event.get_availability_summary()` and the `with_seat_counts()` queryset annotation:

```text
available = max(total_capacity - active_held - confirmed, 0)
```

- `active_held`: `SeatHold` rows with `status='ACTIVE'` and `expires_at > now`.
- `confirmed`: `Booking` rows with `status='CONFIRMED'`.
- Cancelled and expired records are excluded.

### Hold expiry

- Lazy expiry runs during availability reads and inventory mutations.
- The `expire_holds` command performs background or scheduled sweeps.
- Both paths update overdue active holds to `EXPIRED`.
- A frontend countdown is informational only; the server decides whether a hold is still valid.

---

## Installation Instructions

### Prerequisites

- Python 3.13 (the project runtime) with `venv`.
- PostgreSQL installed and running.
- A PostgreSQL user that can create the database and run migrations.
- Windows PowerShell commands are shown below; equivalent commands work on other shells.

### 1. Open the project and activate the virtual environment

```powershell
cd D:\SeatFlow

# Create the environment only if it does not exist
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation for the current session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3. Create the PostgreSQL database

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -f database/init_db.sql
```

Or create `seatflow_db` manually with `psql` or pgAdmin.

### 4. Configure the environment file

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set at least:

- `SECRET_KEY` to a unique, secure value.
- `DB_PASSWORD` to your PostgreSQL password.
- `DEBUG=True` for local development.
- `ALLOWED_HOSTS` if you use a host other than `localhost` or `127.0.0.1`.

Generate a suitable Django secret key with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Never commit `.env`. The repository ignores it through `.gitignore`.

### 5. Apply migrations

```powershell
python backend/manage.py migrate
```

### 6. Optional: seed demonstration data

```powershell
python backend/manage.py seed_demo_data
```

Demo accounts created by the seeder:

- **Customer:** `customer@seatflow.demo` / `SeatFlowDemo123!`
- **Organiser:** `organiser@seatflow.demo` / `SeatFlowDemo123!`

### 7. Optional: start the expiry worker

The application already handles lazy expiry, so the worker is optional for local use. For a continuous background sweep:

```powershell
python backend/manage.py expire_holds --loop --interval 30
```

For a one-off sweep:

```powershell
python backend/manage.py expire_holds
```

### 8. Run the application

```powershell
python backend/manage.py runserver
```

Open `http://127.0.0.1:8000/`.

There is no separate frontend command. Django serves the templates and, in development, the static files.

### Quick command reference

All commands can also be run from the project root without activating the environment:

```powershell
.\.venv\Scripts\python.exe backend/manage.py migrate
.\.venv\Scripts\python.exe backend/manage.py runserver
```

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `SECRET_KEY` | Yes | None | Django secret key. The application raises `RuntimeError` if it is missing. |
| `DEBUG` | No | `False` | Enables Django debug mode. `.env.example` sets `True` for local development. |
| `ALLOWED_HOSTS` | No | `localhost,127.0.0.1` | Comma-separated allowed host names. |
| `DB_NAME` | No | `seatflow_db` | PostgreSQL database name. |
| `DB_USER` | No | `postgres` | PostgreSQL user. |
| `DB_PASSWORD` | No | empty | PostgreSQL password. Required in practice for a password-protected server. |
| `DB_HOST` | No | `127.0.0.1` | PostgreSQL host. |
| `DB_PORT` | No | `5432` | PostgreSQL port. |
| `SEAT_HOLD_DURATION_SECONDS` | No | `120` | Hold TTL in seconds. |

`.env.example` is the committed template. `.env` is local-only and ignored by Git.

---

## Commands to Run Locally

| Task | Command |
|---|---|
| Django system check | `python backend/manage.py check` |
| Create/apply migrations | `python backend/manage.py makemigrations` / `python backend/manage.py migrate` |
| Verify no missing migrations | `python backend/manage.py makemigrations --check --dry-run` |
| Seed demo data | `python backend/manage.py seed_demo_data` |
| Run development server | `python backend/manage.py runserver` |
| Run on a different port | `python backend/manage.py runserver 8001` |
| Sweep expired holds once | `python backend/manage.py expire_holds` |
| Run expiry worker | `python backend/manage.py expire_holds --loop --interval 30` |
| Run tests | `python backend/manage.py test bookings core` |
| Run tests verbosely | `python backend/manage.py test bookings core -v 2` |
| Create an admin user | `python backend/manage.py createsuperuser` |
| Collect static files for deployment | `python backend/manage.py collectstatic` |

From an activated virtual environment, use `python` directly. Without activation, prefix commands with `.\.venv\Scripts\python.exe`.

### Common local issues

- **`SECRET_KEY environment variable is not set`**: create `.env` from `.env.example`.
- **Database connection refused**: confirm PostgreSQL is running and the host/port in `.env` are correct.
- **Permission denied when creating the test database**: grant the configured PostgreSQL user the `CREATEDB` privilege.
- **Port 8000 already in use**: run `python backend/manage.py runserver 8001`.
- **Stale CSS after an update**: refresh with `Ctrl+F5`; shared stylesheet links include `?v=2` cache busting.

---

## Testing Instructions

### Prerequisites

- PostgreSQL must be running.
- The configured database user must be allowed to create and destroy the test database.
- Concurrency tests must run against PostgreSQL. They assert `connection.vendor == 'postgresql'` and use separate database connections and threads.

Django creates a temporary test database named `test_seatflow_db`, applies migrations, runs the suite, and destroys the database.

### Run the full suite

```powershell
python backend/manage.py test bookings core
```

Verbose output with individual test names:

```powershell
python backend/manage.py test bookings core -v 2
```

### Expected result

```text
Found 21 test(s).
System check identified no issues (0 silenced).
...
Ran 21 tests in 211.910s

OK
```

The suite is intentionally slow because the concurrency tests start multiple threads and wait for PostgreSQL lock contention and teardown.

### Test coverage

`backend/bookings/tests.py` covers:

- Valid and invalid seat holds.
- Holding more seats than available.
- Lazy hold expiry, the `expire_holds` command, and the configured 120-second TTL.
- Booking confirmation and duplicate idempotency keys.
- Cancelled holds and seat release.
- Booking cancellation, ownership, and past-event rules.
- Hold ownership enforcement.
- Concurrent holds that must not oversell.
- A six-worker last-seat race where only one worker wins.
- Concurrent duplicate idempotency confirmations that create exactly one booking.
- The hackathon scenario: 10 seats, 8 occupied, four simultaneous 2-seat requests; exactly one additional hold succeeds.

`backend/core/tests.py` covers:

- Anonymous Explore rendering and theme tokens.
- Customer and organiser role restrictions.
- Organiser ownership of event management.
- Capacity reduction protection.
- Booking-detail access restrictions.
- Customer and organiser dashboard rendering.
- Custom 404 handling.
- End-to-end customer and organiser journeys.

### Additional verification

```powershell
python backend/manage.py check
python backend/manage.py makemigrations --check --dry-run
```

Both currently pass with no issues and no pending model changes.

### Last verified result

- Documentation-time verification: **21 tests passed** in 211.910s.
- Earlier final Phase 4 run: **21 tests passed** in 184.541s, with all migrations applied and the secret scan clear.

---

## Deployment Information

### Current deployment status

The repository is **not deployed** and does not include platform-specific deployment artifacts such as a `Dockerfile`, `Procfile`, CI/CD pipeline, or production web-server configuration. It is currently a local-development project.

### Production readiness checklist

Before deploying:

1. **Set production environment values**
   - `DEBUG=False`.
   - A unique, strong `SECRET_KEY` that is not committed.
   - `ALLOWED_HOSTS` set to the real host name(s).
   - Real PostgreSQL credentials for a managed or self-hosted database.

2. **Use PostgreSQL in production**
   - Create the production database.
   - Run `python backend/manage.py migrate` during release.
   - Take backups and monitor connections and locks.

3. **Run the WSGI or ASGI application**
   - WSGI entry point: `config.wsgi:application`.
   - ASGI entry point: `config.asgi:application`.
   - Use a production server such as Gunicorn or uWSGI on Linux. These are not currently listed in `requirements.txt`, so add the chosen server before deployment.
   - Do not use Django's development server in production.

4. **Serve static and media files**
   - Run `python backend/manage.py collectstatic` with `DEBUG=False`.
   - Serve `staticfiles/` through a reverse proxy or CDN. WhiteNoise is not currently installed.
   - Serve uploaded media from `media/` through the web server or object storage. Django only serves media in development when `DEBUG=True`.

5. **Run the expiry worker**
   - Schedule `python backend/manage.py expire_holds` with cron, systemd timers, or Windows Task Scheduler.
   - Alternatively, supervise `python backend/manage.py expire_holds --loop --interval 30`.
   - Lazy expiry keeps availability correct if the worker is temporarily unavailable, but the worker keeps stored statuses tidy.

6. **Harden HTTP security**
   - Terminate TLS at the proxy or load balancer.
   - Add `CSRF_TRUSTED_ORIGINS` for the HTTPS origin if needed.
   - Consider enabling secure cookies and HSTS in production settings. The current settings enable `SESSION_COOKIE_HTTPONLY` and set `X_FRAME_OPTIONS='DENY'`, but do not enable HTTPS-only cookies or HSTS.

7. **Operational checks**
   - Confirm `/`, `/events/`, authentication pages, dashboards, and error pages load.
   - Confirm custom 403/404 pages remain reachable with `DEBUG=False`.
   - Run the PostgreSQL test suite against a staging database before release.
   - Ensure `.env` and other secrets are excluded from source control and deployment logs.

### Not currently included

- Docker or container orchestration.
- CI/CD pipelines.
- Email verification, password reset, or transactional email.
- Payment processing.
- Production logging, monitoring, or alerting configuration.
- Rate limiting beyond Django's built-in protections.

---

## Project Structure

```text
SeatFlow/
├── .env                         # Local secrets and database credentials (gitignored)
├── .env.example                 # Environment variable template
├── .gitignore
├── requirements.txt
├── README.md
├── PROMPTS.md                   # Prompt and verification history
│
├── backend/                     # Django project and business logic
│   ├── manage.py
│   ├── config/                  # Settings, root URLs, WSGI/ASGI
│   ├── accounts/                # Custom User, authentication, roles, settings
│   ├── events/                  # Event model, Explore, event detail, organiser CRUD
│   ├── bookings/                # SeatHold, Booking, transactional services, expiry command
│   └── core/                    # Dashboards, context processors, errors, seed command
│
├── frontend/                    # Presentation layer
│   ├── templates/
│   │   ├── base.html
│   │   ├── base_auth.html
│   │   ├── components/          # Reusable UI partials
│   │   ├── accounts/            # Login, Register, Settings
│   │   ├── dashboard/           # Customer and Organiser dashboards
│   │   ├── events/              # Explore, Details, Create, Manage
│   │   ├── bookings/            # My Bookings, Holds, Details, Overview
│   │   └── errors/              # Custom 403, 404, 500 pages
│   └── static/
│       ├── css/                 # Design tokens and modular stylesheets
│       ├── js/                  # theme.js, navigation.js, app.js
│       ├── images/events/       # Category cover photography
│       └── vendor/              # Local Bootstrap 5.3 and Lucide bundles
│
└── database/                    # Database scripts, documentation, and demo seeds
    ├── init_db.sql              # PostgreSQL database creation
    ├── schema_overview.md       # ER summary and locking notes
    └── seeds/
        └── demo_seed.py         # Demo users, events, and reservations
```

---

## Additional Documentation

- [`PROMPTS.md`](PROMPTS.md): actual Antigravity and OpenCode prompts, AI-generated mistakes, problems encountered, corrections, and verification evidence.
- [`database/schema_overview.md`](database/schema_overview.md): database tables, relationships, availability formula, and locking guarantees.
- [`database/init_db.sql`](database/init_db.sql): PostgreSQL database creation script.
