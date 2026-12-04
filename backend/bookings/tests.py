import threading
from datetime import date, time, timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import IntegrityError, connection, connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, BookingStatus, HoldStatus, SeatHold
from bookings.services import (
    BookingCancellationError,
    HoldAlreadyConfirmedError,
    HoldExpiredError,
    HoldInvalidStateError,
    InsufficientSeatsError,
    InvalidSeatCountError,
    MissingIdempotencyKeyError,
    cancel_booking,
    cancel_seat_hold,
    confirm_seat_hold,
    create_seat_hold,
)
from events.models import Event, EventCategory


class SeatHoldAndBookingTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='buyer@example.com',
            password='StrongPassword123!',
            full_name='Buyer One',
            role=User.Role.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            email='buyer2@example.com',
            password='StrongPassword123!',
            full_name='Buyer Two',
            role=User.Role.CUSTOMER,
        )
        self.organiser = User.objects.create_user(
            email='host@example.com',
            password='StrongPassword123!',
            full_name='Host Organiser',
            role=User.Role.ORGANISER,
        )
        self.event = Event.objects.create(
            organiser=self.organiser,
            title='Tech Architecture Live',
            description='PostgreSQL deep dive.',
            category=EventCategory.TECHNOLOGY,
            date=date.today() + timedelta(days=7),
            start_time=time(18, 0),
            venue='Hall A',
            total_capacity=10,
        )

    def test_valid_and_invalid_seat_holds(self):
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=3)
        self.assertEqual(hold.status, HoldStatus.ACTIVE)
        self.assertEqual(hold.seats_count, 3)
        self.assertGreater(hold.expires_at, timezone.now())

        summary = self.event.get_availability_summary()
        self.assertEqual(summary['active_held_seats'], 3)
        self.assertEqual(summary['confirmed_seats'], 0)
        self.assertEqual(summary['available_seats'], 7)

        for bad_qty in (0, -2, 'invalid', None):
            with self.assertRaises(InvalidSeatCountError):
                create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=bad_qty)

        with self.assertRaises(PermissionDenied):
            create_seat_hold(customer=self.organiser, event_id=self.event.id, seats_count=1)

    def test_holding_more_seats_than_available_fails(self):
        create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=7)
        with self.assertRaises(InsufficientSeatsError) as ctx:
            create_seat_hold(customer=self.other_customer, event_id=self.event.id, seats_count=4)
        self.assertEqual(ctx.exception.available, 3)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 3)

        # Verify HTTP endpoint reports validation error without creating hold
        self.client.force_login(self.other_customer)
        resp = self.client.post(
            reverse('bookings:create_hold', args=[self.event.slug]),
            data={'seats_count': 4},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Only 3 seat(s) remain available')

    def test_hold_expiration_lazy_and_management_command(self):
        expired_hold = SeatHold.objects.create(
            customer=self.customer,
            event=self.event,
            seats_count=6,
            status=HoldStatus.ACTIVE,
            expires_at=timezone.now() - timedelta(minutes=1),
        )

        # Lazy check: availability immediately excludes overdue ACTIVE holds
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 10)
        annotated = Event.objects.with_seat_counts().get(pk=self.event.pk)
        self.assertEqual(annotated.available_seats, 10)
        self.assertEqual(annotated.active_held_seats, 0)

        # Confirming an expired hold fails and transitions it to EXPIRED
        with self.assertRaises(HoldExpiredError):
            confirm_seat_hold(
                customer=self.customer,
                hold_reference=expired_hold.reference,
                idempotency_key='expired-key-1',
            )
        expired_hold.refresh_from_db()
        self.assertEqual(expired_hold.status, HoldStatus.EXPIRED)

        # Management command expires overdue ACTIVE holds in bulk
        stale_hold = SeatHold.objects.create(
            customer=self.other_customer,
            event=self.event,
            seats_count=4,
            status=HoldStatus.ACTIVE,
            expires_at=timezone.now() - timedelta(seconds=10),
        )
        call_command('expire_holds')
        stale_hold.refresh_from_db()
        self.assertEqual(stale_hold.status, HoldStatus.EXPIRED)

    def test_booking_confirmation_and_duplicate_idempotency_keys(self):
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=4)

        with self.assertRaises(MissingIdempotencyKeyError):
            confirm_seat_hold(customer=self.customer, hold_reference=hold.reference, idempotency_key='   ')

        booking, created = confirm_seat_hold(
            customer=self.customer,
            hold_reference=hold.reference,
            idempotency_key='client-idem-abc-123',
        )
        self.assertTrue(created)
        self.assertEqual(booking.status, BookingStatus.CONFIRMED)
        self.assertEqual(booking.seats_count, 4)

        hold.refresh_from_db()
        self.assertEqual(hold.status, HoldStatus.CONFIRMED)

        # Inventory should count the 4 seats once (as confirmed, not held + confirmed)
        summary = self.event.get_availability_summary()
        self.assertEqual(summary['active_held_seats'], 0)
        self.assertEqual(summary['confirmed_seats'], 4)
        self.assertEqual(summary['available_seats'], 6)

        # Repeated confirmation with the same idempotency key returns the original booking
        replay_booking, replay_created = confirm_seat_hold(
            customer=self.customer,
            hold_reference=hold.reference,
            idempotency_key='client-idem-abc-123',
        )
        self.assertFalse(replay_created)
        self.assertEqual(replay_booking.id, booking.id)
        self.assertEqual(replay_booking.reference, booking.reference)
        self.assertEqual(Booking.objects.filter(customer=self.customer, event=self.event).count(), 1)

        # Confirming an already-confirmed hold with a different key is rejected cleanly
        with self.assertRaises(HoldAlreadyConfirmedError):
            confirm_seat_hold(
                customer=self.customer,
                hold_reference=hold.reference,
                idempotency_key='different-key-999',
            )

        # DB unique constraint prevents duplicate (customer, event, idempotency_key)
        with self.assertRaises(IntegrityError):
            Booking.objects.create(
                customer=self.customer,
                event=self.event,
                seats_count=1,
                status=BookingStatus.CONFIRMED,
                idempotency_key='client-idem-abc-123',
            )

    def test_cancelled_hold_cannot_be_confirmed_and_releases_seats(self):
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=5)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 5)

        cancelled_hold, changed = cancel_seat_hold(customer=self.customer, hold_reference=hold.reference)
        self.assertTrue(changed)
        self.assertEqual(cancelled_hold.status, HoldStatus.CANCELLED)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 10)

        with self.assertRaises(HoldInvalidStateError):
            confirm_seat_hold(
                customer=self.customer,
                hold_reference=hold.reference,
                idempotency_key='cancelled-hold-key',
            )

    def test_booking_cancellation_releases_seats_and_respects_ownership(self):
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=4)
        booking, _ = confirm_seat_hold(
            customer=self.customer,
            hold_reference=hold.reference,
            idempotency_key='cancel-test-key',
        )
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 6)

        # Another customer cannot cancel this booking or hold
        with self.assertRaises(PermissionDenied):
            cancel_booking(customer=self.other_customer, booking_reference=booking.reference)

        self.client.force_login(self.other_customer)
        resp_forbidden = self.client.post(reverse('bookings:cancel_booking', args=[booking.reference]))
        self.assertEqual(resp_forbidden.status_code, 403)

        # Owner cancels booking and seats are released
        self.client.force_login(self.customer)
        resp_ok = self.client.post(reverse('bookings:cancel_booking', args=[booking.reference]))
        self.assertEqual(resp_ok.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertIsNotNone(booking.cancelled_at)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 10)

        # Past events cannot be cancelled
        past_event = Event.objects.create(
            organiser=self.organiser,
            title='Past Event',
            description='Already happened.',
            category=EventCategory.CONFERENCES,
            date=date.today() - timedelta(days=2),
            start_time=time(10, 0),
            venue='Old Hall',
            total_capacity=20,
        )
        past_booking = Booking.objects.create(
            customer=self.customer,
            event=past_event,
            seats_count=2,
            status=BookingStatus.CONFIRMED,
            idempotency_key='past-booking-key',
        )
        with self.assertRaises(BookingCancellationError):
            cancel_booking(customer=self.customer, booking_reference=past_booking.reference)

    def test_hold_ownership_enforced(self):
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=2)
        with self.assertRaises(PermissionDenied):
            confirm_seat_hold(
                customer=self.other_customer,
                hold_reference=hold.reference,
                idempotency_key='steal-hold-key',
            )
        with self.assertRaises(PermissionDenied):
            cancel_seat_hold(customer=self.other_customer, hold_reference=hold.reference)

    def test_hold_uses_configured_2_minute_ttl_and_releases_on_expiry(self):
        self.assertEqual(getattr(settings, 'SEAT_HOLD_DURATION_SECONDS', None), 120)
        hold = create_seat_hold(customer=self.customer, event_id=self.event.id, seats_count=3)
        ttl_seconds = (hold.expires_at - hold.created_at).total_seconds()
        self.assertGreaterEqual(ttl_seconds, 115)
        self.assertLessEqual(ttl_seconds, 125)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 7)

        # Simulate 2-minute TTL having elapsed and verify seats are released
        SeatHold.objects.filter(pk=hold.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 10)
        call_command('expire_holds')
        hold.refresh_from_db()
        self.assertEqual(hold.status, HoldStatus.EXPIRED)
        self.assertEqual(self.event.get_availability_summary()['available_seats'], 10)


class PostgreSQLConcurrencyTests(TransactionTestCase):
    """
    Real multi-threaded PostgreSQL TransactionTestCase verifying row-level locking
    (`select_for_update()`) prevents overselling and duplicate bookings under concurrency.
    """

    def setUp(self):
        self.assertEqual(
            connection.vendor,
            'postgresql',
            'Concurrency tests must run against PostgreSQL, not SQLite.',
        )
        self.organiser = User.objects.create_user(
            email='conc_org@example.com',
            password='StrongPassword123!',
            full_name='Concurrency Host',
            role=User.Role.ORGANISER,
        )
        self.customers = [
            User.objects.create_user(
                email=f'conc_cust_{i}@example.com',
                password='StrongPassword123!',
                full_name=f'Customer {i}',
                role=User.Role.CUSTOMER,
            )
            for i in range(6)
        ]

    def test_concurrent_seat_holds_never_oversell_postgresql(self):
        event = Event.objects.create(
            organiser=self.organiser,
            title='High Demand Concert',
            description='Limited capacity test.',
            category=EventCategory.MUSIC,
            date=date.today() + timedelta(days=10),
            start_time=time(20, 0),
            venue='Arena',
            total_capacity=5,
        )

        # 5 concurrent users each request 2 seats out of 5 total -> at most 2 can succeed (4 seats)
        num_workers = 5
        barrier = threading.Barrier(num_workers)
        successes = []
        failures = []
        lock = threading.Lock()

        def worker(idx):
            try:
                barrier.wait(timeout=10)
                hold = create_seat_hold(
                    customer=self.customers[idx],
                    event_id=event.id,
                    seats_count=2,
                )
                with lock:
                    successes.append(hold.id)
            except InsufficientSeatsError as exc:
                with lock:
                    failures.append(str(exc))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(len(successes), 2)
        self.assertEqual(len(failures), 3)

        summary = event.get_availability_summary()
        self.assertEqual(summary['active_held_seats'], 4)
        self.assertEqual(summary['available_seats'], 1)
        self.assertGreaterEqual(summary['available_seats'], 0)

    def test_concurrent_last_seat_race_allows_only_one_winner(self):
        event = Event.objects.create(
            organiser=self.organiser,
            title='Last Seat Race',
            description='1 seat remaining.',
            category=EventCategory.SPORTS,
            date=date.today() + timedelta(days=12),
            start_time=time(18, 0),
            venue='Court 1',
            total_capacity=1,
        )

        num_workers = 6
        barrier = threading.Barrier(num_workers)
        successes = []
        failures = []
        lock = threading.Lock()

        def worker(idx):
            try:
                barrier.wait(timeout=10)
                hold = create_seat_hold(
                    customer=self.customers[idx],
                    event_id=event.id,
                    seats_count=1,
                )
                with lock:
                    successes.append(hold.id)
            except InsufficientSeatsError as exc:
                with lock:
                    failures.append(str(exc))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(num_workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 5)
        self.assertEqual(event.get_availability_summary()['available_seats'], 0)

    def test_concurrent_duplicate_idempotency_confirmation_creates_single_booking(self):
        event = Event.objects.create(
            organiser=self.organiser,
            title='Idempotent Confirmation Race',
            description='Concurrent double-submit protection.',
            category=EventCategory.CONFERENCES,
            date=date.today() + timedelta(days=14),
            start_time=time(10, 0),
            venue='Main Stage',
            total_capacity=10,
        )
        customer = self.customers[0]
        hold = create_seat_hold(customer=customer, event_id=event.id, seats_count=3)

        num_workers = 4
        barrier = threading.Barrier(num_workers)
        results = []
        errors = []
        lock = threading.Lock()

        def worker():
            try:
                barrier.wait(timeout=10)
                booking, created = confirm_seat_hold(
                    customer=customer,
                    hold_reference=hold.reference,
                    idempotency_key='race-idem-key-999',
                )
                with lock:
                    results.append((booking.id, created))
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker) for _ in range(num_workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(errors, [])
        self.assertEqual(len(results), num_workers)
        booking_ids = {r[0] for r in results}
        created_flags = [r[1] for r in results]
        self.assertEqual(len(booking_ids), 1)
        self.assertEqual(created_flags.count(True), 1)
        self.assertEqual(created_flags.count(False), num_workers - 1)
        self.assertEqual(Booking.objects.filter(customer=customer, event=event).count(), 1)
        self.assertEqual(event.get_availability_summary()['available_seats'], 7)

    def test_concurrent_10_seat_event_8_occupied_prevents_overselling_postgresql(self):
        event = Event.objects.create(
            organiser=self.organiser,
            title='10-Seat Hackathon Workshop',
            description='Exact 10-seat concurrency scenario.',
            category=EventCategory.WORKSHOPS,
            date=date.today() + timedelta(days=15),
            start_time=time(15, 0),
            venue='Studio Room',
            total_capacity=10,
        )
        # Occupy 8 seats (6 confirmed + 2 active held -> 2 available)
        Booking.objects.create(
            customer=self.customers[0],
            event=event,
            seats_count=6,
            status=BookingStatus.CONFIRMED,
            idempotency_key='initial-6-seats',
        )
        create_seat_hold(customer=self.customers[1], event_id=event.id, seats_count=2)
        self.assertEqual(event.get_availability_summary()['available_seats'], 2)

        # 4 users simultaneously attempt to hold 2 seats each using separate DB connections
        contenders = self.customers[2:6]
        barrier = threading.Barrier(len(contenders))
        successes = []
        failures = []
        lock = threading.Lock()

        def worker(customer):
            try:
                connections.close_all()
                barrier.wait(timeout=10)
                hold = create_seat_hold(customer=customer, event_id=event.id, seats_count=2)
                with lock:
                    successes.append(hold.id)
            except InsufficientSeatsError as exc:
                with lock:
                    failures.append(str(exc))
            finally:
                connections.close_all()

        threads = [threading.Thread(target=worker, args=(cust,)) for cust in contenders]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 3)

        summary = event.get_availability_summary()
        self.assertEqual(summary['confirmed_seats'], 6)
        self.assertEqual(summary['active_held_seats'], 4)
        self.assertLessEqual(summary['active_held_seats'] + summary['confirmed_seats'], 10)
        self.assertEqual(summary['available_seats'], 0)
        self.assertGreaterEqual(summary['available_seats'], 0)
