from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from accounts.decorators import role_required
from accounts.models import User
from bookings.models import Booking, HoldStatus, SeatHold
from bookings.services import expire_stale_holds
from bookings.views import _get_or_create_hold_idempotency_key

from .forms import EventForm
from .models import Event, EventCategory


def annotate_event_seat_counts(queryset):
    """Annotate Event queryset with PostgreSQL-aggregated confirmed and active held seat counts."""
    return queryset.with_seat_counts()


def explore_events(request):
    """Event discovery page with search, category filter, and date filter."""
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    date_filter = request.GET.get('date_filter', '').strip()

    events_qs = Event.objects.with_seat_counts().select_related('organiser')

    if query:
        events_qs = events_qs.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(venue__icontains=query)
        )

    valid_categories = {choice[0] for choice in EventCategory.choices}
    if category in valid_categories:
        events_qs = events_qs.filter(category=category)
    else:
        category = ''

    today = timezone.localdate()
    if date_filter == 'upcoming':
        events_qs = events_qs.filter(date__gte=today)
    elif date_filter == 'today':
        events_qs = events_qs.filter(date=today)
    elif date_filter == 'week':
        events_qs = events_qs.filter(date__gte=today, date__lte=today + timedelta(days=7))
    elif date_filter == 'month':
        events_qs = events_qs.filter(date__gte=today, date__lte=today + timedelta(days=30))
    else:
        date_filter = ''

    context = {
        'events': events_qs,
        'categories': EventCategory.choices,
        'search_query': query,
        'selected_category': category,
        'selected_date_filter': date_filter,
        'total_matching': events_qs.count(),
    }
    return render(request, 'events/explore.html', context)


def event_detail(request, slug):
    """Event details and real PostgreSQL-backed seat hold / booking UI."""
    event_obj = get_object_or_404(Event.objects.select_related('organiser'), slug=slug)
    now = timezone.now()
    expire_stale_holds(event=event_obj, now=now)

    event = get_object_or_404(
        Event.objects.with_seat_counts(now=now).select_related('organiser'),
        pk=event_obj.pk,
    )

    # Track recently viewed events in session for the Customer Dashboard
    recently_viewed = request.session.get('recently_viewed', [])
    if event.id in recently_viewed:
        recently_viewed.remove(event.id)
    recently_viewed.insert(0, event.id)
    request.session['recently_viewed'] = recently_viewed[:6]

    existing_hold = None
    existing_hold_idempotency_key = ''
    user_bookings = []
    if request.user.is_authenticated and request.user.is_customer:
        existing_hold = (
            SeatHold.objects.filter(
                event=event,
                customer=request.user,
                status=HoldStatus.ACTIVE,
                expires_at__gt=now,
            )
            .order_by('-created_at')
            .first()
        )
        if existing_hold is not None:
            existing_hold_idempotency_key = _get_or_create_hold_idempotency_key(
                request, existing_hold.reference
            )
        user_bookings = (
            Booking.objects.filter(event=event, customer=request.user)
            .order_by('-created_at')[:5]
        )

    context = {
        'event': event,
        'existing_hold': existing_hold,
        'existing_hold_idempotency_key': existing_hold_idempotency_key,
        'user_bookings': user_bookings,
        'hold_duration_seconds': getattr(settings, 'SEAT_HOLD_DURATION_SECONDS', 120),
    }
    return render(request, 'events/event_detail.html', context)


@require_GET
def event_availability_json(request, slug):
    """Return real-time PostgreSQL seat availability after lazy hold expiration."""
    event = get_object_or_404(Event, slug=slug)
    now = timezone.now()
    expire_stale_holds(event=event, now=now)

    refreshed = Event.objects.with_seat_counts(now=now).get(pk=event.pk)
    return JsonResponse(
        {
            'total_capacity': refreshed.total_capacity,
            'available_seats': refreshed.available_seats,
            'active_held_seats': refreshed.active_held_seats,
            'confirmed_seats': refreshed.confirmed_seats,
            'occupancy_percent': refreshed.occupancy_percent,
            'availability_state': refreshed.availability_state,
        }
    )


@role_required(User.Role.ORGANISER)
def create_event(request):
    """Organiser view to create a new event stored in PostgreSQL."""
    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.organiser = request.user
            event.save()
            messages.success(request, f'Event "{event.title}" has been created successfully.')
            return redirect('events:manage_detail', slug=event.slug)
    else:
        form = EventForm()

    return render(request, 'events/create_event.html', {'form': form})


@role_required(User.Role.ORGANISER)
def manage_events(request):
    """Organiser list view showing only events owned by the current organiser."""
    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()

    events_qs = Event.objects.with_seat_counts().filter(organiser=request.user).select_related('organiser')
    if query:
        events_qs = events_qs.filter(Q(title__icontains=query) | Q(venue__icontains=query))
    if category in {c[0] for c in EventCategory.choices}:
        events_qs = events_qs.filter(category=category)
    else:
        category = ''

    context = {
        'events': events_qs,
        'categories': EventCategory.choices,
        'search_query': query,
        'selected_category': category,
    }
    return render(request, 'events/manage_events.html', context)


@role_required(User.Role.ORGANISER)
def manage_event_detail(request, slug):
    """
    Organiser event management & statistics view scoped strictly to the event owner.
    Capacity updates run inside a locked PostgreSQL transaction so concurrent holds
    cannot be violated.
    """
    event_check = get_object_or_404(Event.objects.select_related('organiser'), slug=slug)
    if event_check.organiser_id != request.user.id:
        raise PermissionDenied('You can only manage events that you created.')

    now = timezone.now()
    expire_stale_holds(event=event_check, now=now)

    if request.method == 'POST':
        with transaction.atomic():
            locked_event = Event.objects.select_for_update().get(pk=event_check.pk)
            expire_stale_holds(event=locked_event, now=timezone.now())
            form = EventForm(request.POST, request.FILES, instance=locked_event)
            if form.is_valid():
                form.save()
                messages.success(request, f'"{locked_event.title}" details were updated.')
                return redirect('events:manage_detail', slug=locked_event.slug)
    else:
        form = EventForm(instance=event_check)

    event = get_object_or_404(
        Event.objects.with_seat_counts(now=timezone.now()).select_related('organiser'),
        pk=event_check.pk,
    )
    event_bookings = (
        Booking.objects.filter(event=event)
        .select_related('customer')
        .order_by('-created_at')
    )
    event_holds = (
        SeatHold.objects.filter(event=event, status=HoldStatus.ACTIVE, expires_at__gt=timezone.now())
        .select_related('customer')
        .order_by('expires_at')
    )

    context = {
        'event': event,
        'form': form,
        'event_bookings': event_bookings,
        'event_holds': event_holds,
    }
    return render(request, 'events/manage_event_detail.html', context)
