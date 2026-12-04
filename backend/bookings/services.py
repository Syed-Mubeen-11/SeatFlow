from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from events.models import Event

from .models import Booking, BookingStatus, HoldStatus, SeatHold


class ReservationError(Exception):
    """Base error for seat hold and booking operations."""


class InvalidSeatCountError(ReservationError):
    """Raised when the requested seat quantity is invalid."""


class InsufficientSeatsError(ReservationError):
    """Raised when requested seats exceed available event capacity."""

    def __init__(self, requested, available):
        self.requested = requested
        self.available = available
        if available <= 0:
            message = 'This event is currently sold out with 0 seats available.'
        else:
            message = f'Only {available} seat(s) remain available, so {requested} seat(s) cannot be reserved.'
        super().__init__(message)


class HoldNotFoundError(ReservationError):
    """Raised when a seat hold cannot be found."""


class HoldExpiredError(ReservationError):
    """Raised when attempting to use an expired seat hold."""


class HoldAlreadyConfirmedError(ReservationError):
    """Raised when attempting to confirm or cancel an already confirmed hold."""


class HoldInvalidStateError(ReservationError):
    """Raised when a hold is in a state that disallows the requested action."""


class MissingIdempotencyKeyError(ReservationError):
    """Raised when booking confirmation is attempted without an idempotency key."""


class BookingNotFoundError(ReservationError):
    """Raised when a booking cannot be found."""


class BookingCancellationError(ReservationError):
    """Raised when a booking is ineligible for cancellation."""


def expire_stale_holds(*, event=None, now=None):
    """
    Mark active holds whose expiry timestamp has passed as EXPIRED.
    Used both lazily during inventory checks and by the scheduled expire_holds command.
    """
    if now is None:
        now = timezone.now()

    qs = SeatHold.objects.filter(status=HoldStatus.ACTIVE, expires_at__lte=now)
    if event is not None:
        qs = qs.filter(event=event)
    return qs.update(status=HoldStatus.EXPIRED, updated_at=now)


def create_seat_hold(*, customer, event_id, seats_count, duration_seconds=None):
    """
    Atomically allocate a temporary seat hold using PostgreSQL row-level locking
    on the Event row (`select_for_update()`), preventing concurrent overselling.
    """
    if not getattr(customer, 'is_customer', False):
        raise PermissionDenied('Only customer accounts can place seat holds.')

    try:
        seats_count = int(seats_count)
    except (TypeError, ValueError) as exc:
        raise InvalidSeatCountError('Please enter a valid whole number of seats.') from exc

    if seats_count < 1:
        raise InvalidSeatCountError('You must hold at least 1 seat.')

    if duration_seconds is None:
        duration_seconds = getattr(settings, 'SEAT_HOLD_DURATION_SECONDS', 120)

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as exc:
            raise ReservationError('The selected event no longer exists.') from exc

        now = timezone.now()
        expire_stale_holds(event=event, now=now)

        availability = event.get_availability_summary(now=now)
        available = availability['available_seats']
        if seats_count > available:
            raise InsufficientSeatsError(requested=seats_count, available=available)

        hold = SeatHold.objects.create(
            customer=customer,
            event=event,
            seats_count=seats_count,
            status=HoldStatus.ACTIVE,
            expires_at=now + timedelta(seconds=duration_seconds),
        )
        return hold


def confirm_seat_hold(*, customer, hold_reference, idempotency_key):
    """
    Atomically confirm an active SeatHold into a Booking using a client-supplied
    idempotency key. Returns `(booking, created)` where `created=False` indicates
    an idempotent replay of an existing booking.
    """
    if not getattr(customer, 'is_customer', False):
        raise PermissionDenied('Only customer accounts can confirm bookings.')

    clean_key = (idempotency_key or '').strip()
    if not clean_key:
        raise MissingIdempotencyKeyError('A valid idempotency key is required to confirm a booking.')
    if len(clean_key) > 128:
        raise MissingIdempotencyKeyError('Idempotency key must be 128 characters or fewer.')

    expired_message = None
    with transaction.atomic():
        hold_meta = (
            SeatHold.objects.filter(reference=hold_reference)
            .values('id', 'customer_id', 'event_id')
            .first()
        )
        if not hold_meta:
            raise HoldNotFoundError('Seat hold could not be found.')
        if hold_meta['customer_id'] != customer.id:
            raise PermissionDenied('You do not have permission to confirm this seat hold.')

        # Lock Event first (consistent lock ordering), then lock SeatHold
        event = Event.objects.select_for_update().get(pk=hold_meta['event_id'])
        hold = SeatHold.objects.select_for_update().get(pk=hold_meta['id'])
        now = timezone.now()

        # Idempotent replay check: return original booking for same (customer, event, idempotency_key)
        existing_booking = Booking.objects.filter(
            customer=customer,
            event=event,
            idempotency_key=clean_key,
        ).first()
        if existing_booking is not None:
            return existing_booking, False

        if hold.status == HoldStatus.CONFIRMED:
            raise HoldAlreadyConfirmedError('This seat hold has already been confirmed.')

        if hold.status == HoldStatus.CANCELLED:
            raise HoldInvalidStateError('This seat hold was cancelled and cannot be confirmed.')

        if hold.status == HoldStatus.EXPIRED or hold.expires_at <= now:
            if hold.status == HoldStatus.ACTIVE:
                hold.status = HoldStatus.EXPIRED
                hold.save(update_fields=['status', 'updated_at'])
            expired_message = 'This seat hold has expired. Please place a new hold.'
        else:
            # Belt-and-suspenders capacity check inside the locked transaction
            other_active_held = (
                SeatHold.objects.filter(
                    event=event,
                    status=HoldStatus.ACTIVE,
                    expires_at__gt=now,
                )
                .exclude(pk=hold.pk)
                .aggregate(total=Coalesce(Sum('seats_count'), 0))['total']
            )
            confirmed = Booking.objects.filter(
                event=event,
                status=BookingStatus.CONFIRMED,
            ).aggregate(total=Coalesce(Sum('seats_count'), 0))['total']

            remaining_for_this_hold = event.total_capacity - other_active_held - confirmed
            if hold.seats_count > remaining_for_this_hold:
                raise InsufficientSeatsError(
                    requested=hold.seats_count,
                    available=max(remaining_for_this_hold, 0),
                )

            try:
                with transaction.atomic():
                    hold.status = HoldStatus.CONFIRMED
                    hold.save(update_fields=['status', 'updated_at'])
                    booking = Booking.objects.create(
                        customer=customer,
                        event=event,
                        seat_hold=hold,
                        seats_count=hold.seats_count,
                        status=BookingStatus.CONFIRMED,
                        idempotency_key=clean_key,
                    )
                    return booking, True
            except IntegrityError:
                replay = Booking.objects.filter(
                    customer=customer,
                    event=event,
                    idempotency_key=clean_key,
                ).first()
                if replay is not None:
                    return replay, False
                raise

    if expired_message:
        raise HoldExpiredError(expired_message)


def cancel_seat_hold(*, customer, hold_reference):
    """Cancel an active seat hold and immediately release its seats."""
    if not getattr(customer, 'is_customer', False):
        raise PermissionDenied('Only customer accounts can cancel seat holds.')

    expired_message = None
    with transaction.atomic():
        hold_meta = (
            SeatHold.objects.filter(reference=hold_reference)
            .values('id', 'customer_id', 'event_id')
            .first()
        )
        if not hold_meta:
            raise HoldNotFoundError('Seat hold could not be found.')
        if hold_meta['customer_id'] != customer.id:
            raise PermissionDenied('You do not have permission to cancel this seat hold.')

        Event.objects.select_for_update().get(pk=hold_meta['event_id'])
        hold = SeatHold.objects.select_for_update().get(pk=hold_meta['id'])
        now = timezone.now()

        if hold.status == HoldStatus.CONFIRMED:
            raise HoldAlreadyConfirmedError('This hold has already been confirmed into a booking.')
        if hold.status == HoldStatus.CANCELLED:
            return hold, False
        if hold.status == HoldStatus.EXPIRED or hold.expires_at <= now:
            if hold.status == HoldStatus.ACTIVE:
                hold.status = HoldStatus.EXPIRED
                hold.save(update_fields=['status', 'updated_at'])
            expired_message = 'This seat hold has already expired.'
        else:
            hold.status = HoldStatus.CANCELLED
            hold.save(update_fields=['status', 'updated_at'])
            return hold, True

    if expired_message:
        raise HoldExpiredError(expired_message)


def cancel_booking(*, customer, booking_reference):
    """Cancel an eligible confirmed booking and atomically release seats."""
    if not getattr(customer, 'is_customer', False):
        raise PermissionDenied('Only customer accounts can cancel bookings.')

    with transaction.atomic():
        booking_meta = (
            Booking.objects.filter(reference=booking_reference)
            .values('id', 'customer_id', 'event_id')
            .first()
        )
        if not booking_meta:
            raise BookingNotFoundError('Booking could not be found.')
        if booking_meta['customer_id'] != customer.id:
            raise PermissionDenied('You do not have permission to cancel this booking.')

        event = Event.objects.select_for_update().get(pk=booking_meta['event_id'])
        booking = Booking.objects.select_for_update().get(pk=booking_meta['id'])

        if booking.status == BookingStatus.CANCELLED:
            return booking, False

        if event.date < timezone.localdate():
            raise BookingCancellationError('Past event bookings are no longer eligible for cancellation.')

        booking.status = BookingStatus.CANCELLED
        booking.cancelled_at = timezone.now()
        booking.save(update_fields=['status', 'cancelled_at', 'updated_at'])
        return booking, True
