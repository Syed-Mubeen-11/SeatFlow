# SeatFlow — AI Prompt & Development Log

This document records how AI tools were used during SeatFlow development, the issues identified, and the steps taken to correct and verify them.

## 1. Tools Used

| Tool |
|---|
| Google Antigravity |
| OpenCode |

Development took place from 2–4 December 2026. The implementation work was carried out primarily in Antigravity.

## 2. Main Development Prompts

| Phase | Prompt objective |
|---|---|
| Phase 1 — Foundation and UI | Set up the Django project and create the responsive SeatFlow interface using the Sunset Luxe design system, with light and dark themes. |
| Phase 2 — Backend | Configure PostgreSQL; implement accounts, roles, events, seat holds, booking confirmation, cancellation, expiry, and database-level inventory protection. |
| Phase 3 — Integration | Connect the customer and organiser pages to real Django functionality, including event availability, hold countdowns, bookings, and cancellation. |
| Phase 4 — Testing | Test authentication, permissions, event management, hold expiry, idempotency, availability reconciliation, and concurrent booking behaviour. |
| Documentation | Update `README.md` and create this `PROMPTS.md` using the available development history. |

Additional refinement requests addressed the dashboard layout, removal of the Appearance card from Settings, and instructions for running the frontend and backend.

## 3. Issues Identified and Corrections

### 3.1 Expired hold status was not saved

**Issue:** A test found that an expired hold remained `ACTIVE` after confirmation was rejected.

**Cause:** The service raised an exception inside a database transaction. This rolled back the status change to `EXPIRED`.

**Correction:** The service now commits the status change before raising the expiry error outside the transaction.

**Verification:** The previously failing test passed after the correction. The later test runs also passed.

### 3.2 Dashboard content overflowed

**Issue:** The dashboard event rows overflowed their cards, even after an initial layout adjustment.

**Cause:** A Tailwind-style `min-w-0` utility was used in a Bootstrap project, and the flex layout did not constrain the text column adequately.

**Correction:** The row layout was changed to CSS Grid using `minmax(0, 1fr)`, overflow was contained, upcoming events were limited to three cards, and stylesheet cache-busting was added.

**Verification:** The dashboard returned HTTP 200 and the expected layout markers were checked. A hard refresh was recommended to load the updated CSS.

### 3.3 Local environment secret appeared in development output

**Issue:** The local `.env` contents, including a database password, were printed in the development transcript.

**Correction and mitigation:** The secret is not reproduced in this document. `.env` is excluded through `.gitignore`, and the recorded final source scan found no matching secret material. The repository had no commits at the time of the recorded check.

**Lesson:** Inspect only environment-variable names or masked values. Never print or commit `.env` contents.

## 4. Testing and Verification

The recorded final verification included:

```powershell
.\.venv\Scripts\python.exe backend\manage.py check
.\.venv\Scripts\python.exe backend\manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe backend\manage.py test bookings core
```

Recorded results:

- Django system check: no issues.
- Migration check: no changes detected.
- Automated tests: **21 passed**.
- PostgreSQL concurrency tests covered simultaneous holds, a last-seat race, duplicate confirmation requests, and the 10-seat challenge scenario.
- Recorded route checks included customer and organiser pages, plus expected 403 and 404 responses.

The concurrency tests reported that successful holds did not exceed event capacity and repeated confirmation with the same idempotency key created only one booking.

## 5. Known Limitations at the Time of This Log

- Deployment had not yet been performed; production behaviour was therefore not verified.
- Browser screenshot verification was unavailable. UI checks relied on rendered HTML, HTTP responses, and automated tests.
- Docker, CI/CD, email, and payment integrations were not part of the implementation.

## 6. Responsible Use of AI

AI tools were used to assist with implementation and documentation. Their output was reviewed, errors were investigated, and corrections were tested. Test results in this document reflect the recorded development logs; they should not be interpreted as proof of deployment readiness.

The developer should be prepared to explain the database transaction strategy, hold-expiry behaviour, idempotency handling, ownership checks, and concurrency tests.
