from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.text import slugify


class EventCategory(models.TextChoices):
    MUSIC = 'MUSIC', 'Music'
    TECHNOLOGY = 'TECHNOLOGY', 'Technology'
    WORKSHOPS = 'WORKSHOPS', 'Workshops'
    EDUCATION = 'EDUCATION', 'Education'
    SPORTS = 'SPORTS', 'Sports'
    CONFERENCES = 'CONFERENCES', 'Conferences'


CATEGORY_DEFAULT_COVERS = {
    EventCategory.MUSIC: 'images/events/music.jpg',
    EventCategory.TECHNOLOGY: 'images/events/technology.jpg',
    EventCategory.WORKSHOPS: 'images/events/workshops.jpg',
    EventCategory.EDUCATION: 'images/events/education.jpg',
    EventCategory.SPORTS: 'images/events/sports.jpg',
    EventCategory.CONFERENCES: 'images/events/conferences.jpg',
}


class EventQuerySet(models.QuerySet):
    """Custom QuerySet with Cartesian-safe PostgreSQL seat inventory annotations."""

    def with_seat_counts(self, now=None):
        from bookings.models import Booking, BookingStatus, HoldStatus, SeatHold

        if now is None:
            now = timezone.now()

        confirmed_subquery = (
            Booking.objects.filter(event=OuterRef('pk'), status=BookingStatus.CONFIRMED)
            .values('event')
            .annotate(total=Sum('seats_count'))
            .values('total')[:1]
        )

        active_holds_subquery = (
            SeatHold.objects.filter(
                event=OuterRef('pk'),
                status=HoldStatus.ACTIVE,
                expires_at__gt=now,
            )
            .values('event')
            .annotate(total=Sum('seats_count'))
            .values('total')[:1]
        )

        return self.annotate(
            _confirmed_seats=Coalesce(
                Subquery(confirmed_subquery, output_field=IntegerField()),
                Value(0),
            ),
            _active_held_seats=Coalesce(
                Subquery(active_holds_subquery, output_field=IntegerField()),
                Value(0),
            ),
        )


class Event(models.Model):
    """Core Event entity owned by an Organiser."""

    organiser = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organised_events',
    )
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=230, unique=True, blank=True)
    description = models.TextField()
    category = models.CharField(
        max_length=30,
        choices=EventCategory.choices,
        default=EventCategory.CONFERENCES,
    )
    date = models.DateField()
    start_time = models.TimeField()
    venue = models.CharField(max_length=200)
    total_capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    image = models.ImageField(upload_to='events/', blank=True, null=True)
    cover_preset = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ['date', 'start_time', 'id']
        indexes = [
            models.Index(fields=['date', 'start_time'], name='event_date_time_idx'),
            models.Index(fields=['category'], name='event_category_idx'),
            models.Index(fields=['organiser', 'date'], name='event_org_date_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(total_capacity__gte=1),
                name='event_total_capacity_positive',
            ),
        ]

    def __str__(self):
        return f'{self.title} ({self.date})'

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)[:180] or 'event'
            slug = base_slug
            counter = 1
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base_slug}-{counter}'
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def cover_static_path(self):
        if self.cover_preset:
            return self.cover_preset
        return CATEGORY_DEFAULT_COVERS.get(self.category, 'images/events/conferences.jpg')

    def get_availability_summary(self, now=None):
        """
        Consistent server-side availability calculation:
        Available Seats = Total Capacity - Active Held Seats - Confirmed Booked Seats
        Expired and cancelled holds and cancelled bookings are excluded.
        """
        from bookings.models import BookingStatus, HoldStatus

        if now is None:
            now = timezone.now()

        confirmed = (
            self.bookings.filter(status=BookingStatus.CONFIRMED).aggregate(
                total=Coalesce(Sum('seats_count'), 0)
            )['total']
        )
        active_held = (
            self.seat_holds.filter(status=HoldStatus.ACTIVE, expires_at__gt=now).aggregate(
                total=Coalesce(Sum('seats_count'), 0)
            )['total']
        )
        available = max(self.total_capacity - active_held - confirmed, 0)
        return {
            'total_capacity': self.total_capacity,
            'active_held_seats': active_held,
            'confirmed_seats': confirmed,
            'reserved_seats': active_held + confirmed,
            'available_seats': available,
        }

    @property
    def confirmed_seats(self):
        if hasattr(self, '_confirmed_seats') and self._confirmed_seats is not None:
            return self._confirmed_seats
        return self.get_availability_summary()['confirmed_seats']

    @property
    def active_held_seats(self):
        if hasattr(self, '_active_held_seats') and self._active_held_seats is not None:
            return self._active_held_seats
        return self.get_availability_summary()['active_held_seats']

    @property
    def reserved_seats(self):
        return self.confirmed_seats + self.active_held_seats

    @property
    def available_seats(self):
        return max(self.total_capacity - self.reserved_seats, 0)

    @property
    def occupancy_percent(self):
        if self.total_capacity <= 0:
            return 0
        return min(round((self.reserved_seats / self.total_capacity) * 100), 100)

    @property
    def availability_state(self):
        avail = self.available_seats
        if avail <= 0:
            return 'sold_out'
        if self.total_capacity > 0 and (avail / self.total_capacity) <= 0.2:
            return 'limited'
        return 'available'

    @property
    def is_upcoming(self):
        return self.date >= timezone.localdate()
