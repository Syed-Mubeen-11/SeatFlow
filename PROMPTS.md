# SeatFlow — AI Prompt & Development Log

This document records how AI tools were used during SeatFlow development, the main development prompts, issues identified, and the steps taken to correct and verify them.

## 1. Tools Used

- Google Antigravity
- OpenCode

Google Antigravity was primarily used for project implementation, including the frontend, backend, integration, and testing. OpenCode was used to assist with README and PROMPTS documentation.

## 2. Main Development Prompts

| Phase | Prompt Objective |
|---|---|
| Phase 1 — Foundation and UI | Set up the Django project and create a responsive SeatFlow interface using the Sunset Luxe design system, with light and dark themes. |
| Phase 2 — Backend | Configure PostgreSQL and implement user accounts, roles, events, seat holds, booking confirmation, cancellation, expiry, and database-level inventory protection. |
| Phase 3 — Integration | Connect customer and organiser pages to Django functionality, including event availability, hold countdowns, bookings, and cancellation. |
| Phase 4 — Testing | Test authentication, permissions, event management, hold expiry, idempotency, availability reconciliation, and concurrent booking behaviour. |
| Phase 5 — Deployment | Configure the production environment, connect the PostgreSQL database, deploy the application, and verify the live application. |
| Documentation | Prepare the README and PROMPTS documentation. |

Additional refinement prompts addressed dashboard layout improvements, removal of the Appearance card from Settings, and instructions for running the frontend and backend.

## 3. Issues Identified and Corrections

### 3.1 Expired Hold Status Was Not Saved

**Issue:** A test found that an expired hold remained `ACTIVE` after confirmation was rejected.

**Cause:** The service raised an exception inside a database transaction, causing the status change to `EXPIRED` to be rolled back.

**Correction:** The service was updated to commit the status change before raising the expiry error outside the transaction.

**Verification:** The previously failing test passed after the correction.

### 3.2 Dashboard Content Overflowed

**Issue:** Dashboard event rows overflowed their cards, even after an initial layout adjustment.

**Cause:** A Tailwind-style `min-w-0` utility was used in a Bootstrap project, and the flex layout did not adequately constrain the text column.

**Correction:** The layout was changed to CSS Grid using `minmax(0, 1fr)`. Overflow was contained, upcoming events were limited to three cards, and stylesheet cache-busting was added.

**Verification:** The dashboard returned HTTP 200, and the expected layout markers were checked.

### 3.3 Environment Secret Appeared in Development Output

**Issue:** Local `.env` contents, including a database password, appeared in the development transcript.

**Correction:** The secret was excluded from the documentation, `.env` was added to `.gitignore`, and a source scan was performed to check for exposed secret material.

**Lesson:** Environment variables should be inspected using variable names or masked values. Sensitive credentials should never be printed or committed to the repository.

## 4. Testing and Verification

The following commands were used for project verification:

```powershell
.\.venv\Scripts\python.exe backend\manage.py check
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend\manage.py test bookings core
```

**Recorded Test Results:**

- Django system check completed without issues.
- Migration check reported no changes.
- Automated tests: **21 passed**.
- PostgreSQL concurrency tests covered simultaneous holds, last-seat booking races, duplicate confirmation requests, and the 10-seat challenge scenario.
- Route checks covered customer and organiser pages, including expected 403 and 404 responses.

The tests verified that successful holds did not exceed event capacity and that repeated booking confirmation requests using the same idempotency key did not create duplicate bookings.

The application was deployed on Render and connected to a PostgreSQL database. Demo data was successfully seeded into the production database.

**Live Application:** https://seatflow-hwyh.onrender.com

## 5. Responsible Use of AI

AI tools were used to assist with project development, debugging, testing, and documentation. Generated suggestions were reviewed, and identified issues were investigated and corrected. Testing was performed to verify the implemented functionality.
