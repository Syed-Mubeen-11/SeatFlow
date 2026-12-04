# SeatFlow --- Event Booking Platform

> **Discover events. Reserve your place. Experience more.**

SeatFlow is a Django and PostgreSQL event-booking platform designed for
events with limited seating capacity. Customers can discover events,
temporarily hold seats, confirm bookings, and manage reservations.
Organisers can create events, manage capacity, and monitor bookings.

The platform focuses on reliable seat inventory management, including
temporary holds, automatic expiry handling, idempotent booking
confirmation, and concurrency-safe updates that prevent overselling.

**Live Application:** [Visit SeatFlow](https://seatflow-hwyh.onrender.com)

------------------------------------------------------------------------

## Table of Contents

-   [Features](#features)
-   [Technology Stack](#technology-stack)
-   [How Seat Reservation Works](#how-seat-reservation-works)
-   [Architecture](#architecture)
-   [Getting Started](#getting-started)
-   [Environment Variables](#environment-variables)
-   [Demo Accounts](#demo-accounts)
-   [Running Tests](#running-tests)
-   [Management Commands](#management-commands)
-   [Project Structure](#project-structure)
-   [Documentation](#documentation)
-   [Future Enhancements](#future-enhancements)

------------------------------------------------------------------------

## Features

### Customer

-   Register and log in using an email address.
-   Browse and search events with category and date filters.
-   View event details, organiser information, and current seat
    availability.
-   Select a seat quantity and place a temporary seat hold.
-   View active holds with an expiry countdown.
-   Confirm a hold and receive a booking reference.
-   Safely retry booking confirmation without creating duplicate
    bookings.
-   View booking history and filter bookings by status.
-   Cancel eligible holds and confirmed bookings.

### Organiser

-   Create, update, and manage events.
-   Set event capacity and view remaining availability.
-   View event-specific active holds and confirmed bookings.
-   Access an organiser dashboard with event and booking statistics.
-   Review bookings across owned events.
-   Manage only events belonging to their account.

### Platform

-   Separate customer and organiser roles with server-side permission
    checks.
-   Responsive interface with light and dark themes.
-   Sunset Luxe visual design system.
-   Reusable Django template components.
-   Custom error pages and user feedback notifications.
-   PostgreSQL-backed persistence.
-   Demo data seeding command.

------------------------------------------------------------------------

## Technology Stack

  Layer                  Technology
  ---------------------- -------------------------------------------
  Programming language   Python 3.13
  Backend framework      Django 5.2
  Database               PostgreSQL
  Database driver        psycopg 3
  Frontend               Django Templates, HTML5, CSS3, JavaScript
  UI framework           Bootstrap 5.3
  Icons                  Lucide
  Configuration          python-dotenv
  Image support          Pillow
  Testing                Django TestCase and TransactionTestCase
  Deployment             Render

The frontend is rendered by Django. A separate frontend server or
JavaScript build process is not required.

------------------------------------------------------------------------

## How Seat Reservation Works

SeatFlow calculates availability on the server:

``` text
Available Seats = Total Capacity
                - Active Held Seats
                - Confirmed Booked Seats
```

### Reservation lifecycle

1.  A customer selects an event and the number of seats.
2.  SeatFlow checks availability and creates a temporary hold.
3.  The hold remains valid for the configured duration (120 seconds by
    default).
4.  The customer can confirm the hold before it expires.
5.  On confirmation, SeatFlow creates a booking and marks the hold as
    confirmed.
6.  Customers can cancel eligible reservations, releasing the seats back
    to inventory.
7.  Expired holds no longer reduce available capacity.

### Reliability and concurrency

SeatFlow uses PostgreSQL transactions and row-level locking to protect
inventory updates.

-   Inventory mutations are performed inside database transactions.
-   Event rows are locked before capacity is checked and updated.
-   Expired holds are excluded from availability calculations.
-   Booking confirmation uses a client-supplied idempotency key.
-   A repeated confirmation with the same key returns the existing
    booking rather than creating another one.
-   Database uniqueness constraints provide an additional safeguard
    against duplicate bookings.
-   Ownership and role permissions are checked on the server.

These mechanisms are designed to prevent overselling when multiple
customers attempt to reserve seats at the same time.

------------------------------------------------------------------------

## Architecture

### Request flow

``` text
Browser
   |
   v
Django URL Configuration
   |
   v
Django Views and Authentication
   |
   v
Booking / Inventory Service Layer
   |
   v
Django ORM and PostgreSQL
   |
   v
Django Templates
   |
   v
HTML, CSS and JavaScript
```

### Django applications

  -----------------------------------------------------------------------
  Application                         Responsibility
  ----------------------------------- -----------------------------------
  `accounts`                          Custom user model, authentication,
                                      roles, and profile settings

  `events`                            Event creation, event discovery,
                                      event details, and availability

  `bookings`                          Seat holds, bookings, reservation
                                      services, and hold expiry

  `core`                              Dashboards, shared functionality,
                                      error handling, and demo data
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## Getting Started

Follow these instructions to run SeatFlow locally.

### Prerequisites

-   Python 3.13
-   PostgreSQL
-   Git
-   PowerShell (commands below are written for Windows)

### 1. Clone the repository

``` powershell
git clone https://github.com/Syed-Mubeen-11/SeatFlow.git
cd SeatFlow
```

### 2. Create and activate a virtual environment

``` powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell prevents environment activation, run:

``` powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

``` powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 4. Create a PostgreSQL database

Create a database named `seatflow_db` using PostgreSQL or pgAdmin.

If `psql` is available on your PATH, you can use the provided SQL
script:

``` powershell
psql -U postgres -f database/init_db.sql
```

### 5. Configure environment variables

Create your local environment file:

``` powershell
Copy-Item .env.example .env
```

Update `.env` with your local PostgreSQL credentials and a unique Django
secret key.

At minimum, configure:

``` env
SECRET_KEY=replace-with-a-secure-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

DB_NAME=seatflow_db
DB_USER=postgres
DB_PASSWORD=your_postgresql_password
DB_HOST=127.0.0.1
DB_PORT=5432

SEAT_HOLD_DURATION_SECONDS=120
```

Do not commit `.env` or share secret keys and database passwords.

### 6. Apply database migrations

``` powershell
python backend/manage.py migrate
```

### 7. Load demo data (optional)

``` powershell
python backend/manage.py seed_demo_data
```

See [Demo Accounts](#demo-accounts) for the sample login details.

### 8. Start the development server

``` powershell
python backend/manage.py runserver
```

Open <http://127.0.0.1:8000/> in your browser.

------------------------------------------------------------------------

## Environment Variables

  ------------------------------------------------------------------------------
  Variable                       Description             Default
  ------------------------------ ----------------------- -----------------------
  `SECRET_KEY`                   Django secret key;      None
                                 required                

  `DEBUG`                        Enables or disables     `False`
                                 debug mode              

  `ALLOWED_HOSTS`                Comma-separated allowed `localhost,127.0.0.1`
                                 host names              

  `DB_NAME`                      PostgreSQL database     `seatflow_db`
                                 name                    

  `DB_USER`                      PostgreSQL username     `postgres`

  `DB_PASSWORD`                  PostgreSQL password     Empty

  `DB_HOST`                      PostgreSQL host name    `127.0.0.1`

  `DB_PORT`                      PostgreSQL port         `5432`

  `SEAT_HOLD_DURATION_SECONDS`   Duration of a temporary `120`
                                 seat hold               
  ------------------------------------------------------------------------------

For deployment, configure environment variables through the hosting
provider rather than committing credentials to the repository.

------------------------------------------------------------------------

## Demo Accounts

The demo data command creates sample customer and organiser accounts.

  Role        Email                       Password
  ----------- --------------------------- --------------------
  Customer    `customer@seatflow.demo`    `SeatFlowDemo123!`
  Organiser   `organiser@seatflow.demo`   `SeatFlowDemo123!`

**Note:** These are demonstration credentials only. Do not use them for
real accounts or production activity. Disable or change demo credentials
before using the application beyond evaluation.

------------------------------------------------------------------------

## Running Tests

SeatFlow includes tests for reservation rules, permissions, booking
workflows, and concurrency behaviour.

Run the test suite:

``` powershell
python backend/manage.py test bookings core
```

Run with detailed output:

``` powershell
python backend/manage.py test bookings core -v 2
```

Run Django's system check:

``` powershell
python backend/manage.py check
```

Check for model changes that have not been added to migrations:

``` powershell
python backend/manage.py makemigrations --check --dry-run
```

### Test coverage

The test suite covers:

-   Valid and invalid seat holds.
-   Requests exceeding available capacity.
-   Hold expiry and seat release.
-   Booking confirmation and repeated idempotent requests.
-   Booking and hold ownership checks.
-   Booking cancellation rules.
-   Concurrent reservation attempts and overselling prevention.
-   Role-based access and organiser event ownership.
-   Customer and organiser dashboard workflows.

**Recorded test result:** 21 tests passed in the documented PostgreSQL
test run. Run the commands above in your environment to verify the
current checkout.

Concurrency tests should be run against PostgreSQL because they rely on
database row-level locking.

------------------------------------------------------------------------

## Management Commands

  --------------------------------------------------------------------------------------------------
  Command                                                        Purpose
  -------------------------------------------------------------- -----------------------------------
  `python backend/manage.py migrate`                             Apply database migrations

  `python backend/manage.py seed_demo_data`                      Create demonstration data

  `python backend/manage.py expire_holds`                        Expire overdue active holds once

  `python backend/manage.py expire_holds --loop --interval 30`   Run a continuous hold-expiry worker

  `python backend/manage.py createsuperuser`                     Create a Django administrator

  `python backend/manage.py collectstatic`                       Collect static files
  --------------------------------------------------------------------------------------------------

SeatFlow also checks for expired holds during relevant availability
reads and inventory operations. The expiry worker can be used to keep
stored hold statuses up to date.

------------------------------------------------------------------------

## Project Structure

``` text
SeatFlow/
├── backend/
│   ├── manage.py
│   ├── config/                 # Django project configuration
│   ├── accounts/               # Authentication and user roles
│   ├── events/                 # Event management and discovery
│   ├── bookings/               # Holds, bookings, and reservation services
│   └── core/                   # Dashboards and shared functionality
│
├── frontend/
│   ├── templates/              # Django HTML templates
│   │   ├── accounts/
│   │   ├── dashboard/
│   │   ├── events/
│   │   ├── bookings/
│   │   ├── errors/
│   │   └── components/
│   └── static/
│       ├── css/
│       ├── js/
│       ├── images/
│       └── vendor/
│
├── database/
│   ├── init_db.sql
│   ├── schema_overview.md
│   └── seeds/
│       └── demo_seed.py
│
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── PROMPTS.md
```

------------------------------------------------------------------------

## Documentation

-   **[PROMPTS.md](PROMPTS.md)** --- Development prompts, tools used,
    issues encountered, corrections, and verification notes.
-   **[database/schema_overview.md](database/schema_overview.md)** ---
    Database structure, relationships, availability calculation, and
    locking approach.
-   **[database/init_db.sql](database/init_db.sql)** --- PostgreSQL
    database initialisation script.

------------------------------------------------------------------------

## Future Enhancements

Potential areas for future development include:

-   Email verification and password recovery.
-   Payment gateway integration.
-   Automated notifications for booking updates.
-   Production monitoring, structured logging, and alerting.
-   Automated deployment and continuous integration.

------------------------------------------------------------------------

