import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from events.models import Event


class HoldStatus(models.TextChoices):
    ACTIVE = 'ACTIVE', 'Temporarily Held'
    CONFIRMED = 'CONFIRMED', 'Confirmed'
    EXPIRED = 'EXPIRED', 'Expired'
    CANCELLED = 'CANCELLED', 'Cancelled'


class BookingStatus(models.TextChoices):
    CONFIRMED = 'CONFIRMED', 'Confirmed'
    CANCELLED = 'CANCELLED', 'Cancelled'


def generate_hold_reference():
    return f'HLD-{uuid.uuid4().hex[:8].upper()}'


def generate_booking_reference():
    return f'SF-{uuid.uuid4().hex[:8].upper()}'


class SeatHold(models.Model):
    """Temporary seat reservation with server-enforced expiration."""

    reference = models.CharField(
        max_length=24,
        unique=True,
        default=generate_hold_reference,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='seat_holds',
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='seat_holds',
    )
    seats_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    expires_at = models.DateTimeField()
    status = models.CharField(
        max_length=20,
        choices=HoldStatus.choices,
        default=HoldStatus.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event', 'status', 'expires_at'], name='hold_event_status_exp_idx'),
            models.Index(fields=['customer', 'status', 'expires_at'], name='hold_cust_status_exp_idx'),
            models.Index(fields=['status', 'expires_at'], name='hold_status_exp_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(seats_count__gte=1),
                name='seathold_seats_positive',
            ),
        ]

    def __str__(self):
        return f'{self.reference} — {self.event.title} ({self.seats_count} seats, {self.display_status})'

    @property
    def is_active(self):
        return self.status == HoldStatus.ACTIVE and self.expires_at > timezone.now()

    @property
    def display_status(self):
        if self.status == HoldStatus.ACTIVE and self.expires_at <= timezone.now():
            return HoldStatus.EXPIRED
        return self.status

    @property
    def display_status_label(self):
        return HoldStatus(self.display_status).label


class Booking(models.Model):
    """Confirmed (or subsequently cancelled) seat booking backed by idempotency keys."""

    reference = models.CharField(
        max_length=24,
        unique=True,
        default=generate_booking_reference,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='bookings',
    )
    seat_hold = models.OneToOneField(
        SeatHold,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='booking',
    )
    seats_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(
        max_length=20,
        choices=BookingStatus.choices,
        default=BookingStatus.CONFIRMED,
    )
    idempotency_key = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event', 'status'], name='booking_event_status_idx'),
            models.Index(fields=['customer', 'status'], name='booking_cust_status_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['customer', 'event', 'idempotency_key'],
                name='uniq_booking_customer_event_idempotency',
            ),
            models.CheckConstraint(
                condition=Q(seats_count__gte=1),
                name='booking_seats_positive',
            ),
            models.CheckConstraint(
                condition=~Q(idempotency_key=''),
                name='booking_idempotency_non_empty',
            ),
        ]

    def __str__(self):
        return f'{self.reference} — {self.event.title} ({self.seats_count} seats, {self.status})'

    @property
    def display_status(self):
        return self.status

    @property
    def display_status_label(self):
        return BookingStatus(self.status).label

    @property
    def is_cancellable(self):
        return self.status == BookingStatus.CONFIRMED and self.event.date >= timezone.localdate()
