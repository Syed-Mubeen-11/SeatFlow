# SeatFlow Database Architecture

SeatFlow uses **PostgreSQL** as the single source of truth for users, events, temporary seat holds, and confirmed bookings.

## Core Tables (Managed via Django Migrations)

1. **`accounts_user`**
   - Email-authenticated custom user (`USERNAME_FIELD = 'email'`).
   - Enforces `role` (`CUSTOMER` or `ORGANISER`) server-side.

2. **`events_event`**
   - Owned by an organiser (`organiser_id -> accounts_user.id`).
   - Tracks `title`, `slug`, `category`, `date`, `start_time`, `venue`, `total_capacity` (`>= 1` check constraint), and timestamps.
   - Indexed on `(date, start_time)`, `category`, and `(organiser, date)`.

3. **`bookings_seathold`**
   - Links `customer_id -> accounts_user.id` and `event_id -> events_event.id`.
   - Unique `reference` (`HLD-XXXXXXXX`), `seats_count` (`>= 1` check constraint), `expires_at`, and `status` (`ACTIVE`, `CONFIRMED`, `EXPIRED`, `CANCELLED`).
   - Indexed on `(event, status, expires_at)`, `(customer, status, expires_at)`, and `(status, expires_at)`.

4. **`bookings_booking`**
   - Links `customer_id -> accounts_user.id`, `event_id -> events_event.id`, and `seat_hold_id -> bookings_seathold.id` (`OneToOneField`).
   - Unique `reference` (`SF-XXXXXXXX`), `seats_count` (`>= 1` check constraint), `status` (`CONFIRMED`, `CANCELLED`), `idempotency_key`, and `cancelled_at`.
   - Enforces a composite `UniqueConstraint` on `(customer, event, idempotency_key)` to prevent duplicate bookings on repeated confirmation requests.

## Availability & Concurrency Guarantees

- **Availability formula:**
  `Available Seats = Total Capacity - Active Held Seats (status='ACTIVE' AND expires_at > now) - Confirmed Booked Seats (status='CONFIRMED')`
- **Row-level locking:**
  All seat hold creations, confirmations, hold/booking cancellations, and organiser capacity updates acquire a PostgreSQL `SELECT ... FOR UPDATE` lock on the `events_event` row inside `transaction.atomic()`, guaranteeing atomic inventory checks, no negative availability, and zero overselling under concurrency.
