from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.shortcuts import redirect, render
from django.utils import timezone

from bookings.models import Booking, BookingStatus, HoldStatus, SeatHold
from bookings.services import expire_stale_holds
from bookings.views import _get_or_create_hold_idempotency_key
from events.models import Event


def home_view(request):
    """Route authenticated users to their role dashboard and guests to Explore Events."""
    if request.user.is_authenticated:
        return redirect('core:dashboard')
    return redirect('events:explore')


@login_required
def dashboard_view(request):
    """Dispatch to Customer or Organiser dashboard based on server-side user role."""
    if request.user.is_organiser:
        return _organiser_dashboard(request)
    return _customer_dashboard(request)


def _customer_dashboard(request):
    now = timezone.now()
    today = timezone.localdate()
    expire_stale_holds(now=now)

    all_events = list(Event.objects.with_seat_counts(now=now).select_related('organiser'))
    total_events = len(all_events)
    total_capacity = sum(e.total_capacity for e in all_events)
    available_seats = sum(e.available_seats for e in all_events)

    user_bookings_qs = Booking.objects.filter(customer=request.user).select_related('event', 'event__organiser')
    confirmed_bookings_count = user_bookings_qs.filter(status=BookingStatus.CONFIRMED).count()

    active_holds = list(
        SeatHold.objects.filter(
            customer=request.user,
            status=HoldStatus.ACTIVE,
            expires_at__gt=now,
        )
        .select_related('event', 'event__organiser')
        .order_by('expires_at')[:4]
    )
    for hold in active_holds:
        hold.idempotency_key = _get_or_create_hold_idempotency_key(request, hold.reference)

    recent_bookings = list(user_bookings_qs.order_by('-created_at')[:5])
    upcoming_events = [e for e in all_events if e.date >= today][:3]

    recent_ids = request.session.get('recently_viewed', [])
    events_by_id = {e.id: e for e in all_events}
    recently_viewed_events = [events_by_id[eid] for eid in recent_ids if eid in events_by_id][:4]

    context = {
        'total_events': total_events,
        'total_capacity': total_capacity,
        'available_seats': available_seats,
        'confirmed_bookings_count': confirmed_bookings_count,
        'upcoming_events': upcoming_events,
        'recently_viewed_events': recently_viewed_events,
        'recent_bookings': recent_bookings,
        'active_holds': active_holds,
    }
    return render(request, 'dashboard/customer_dashboard.html', context)


def _organiser_dashboard(request):
    now = timezone.now()
    expire_stale_holds(now=now)

    organiser_events = list(
        Event.objects.with_seat_counts(now=now)
        .filter(organiser=request.user)
        .select_related('organiser')
    )
    total_events_created = len(organiser_events)
    total_capacity = sum(e.total_capacity for e in organiser_events)
    available_seats = sum(e.available_seats for e in organiser_events)

    active_holds_seats = (
        SeatHold.objects.filter(
            event__organiser=request.user,
            status=HoldStatus.ACTIVE,
            expires_at__gt=now,
        ).aggregate(total=Coalesce(Sum('seats_count'), 0))['total']
    )

    organiser_bookings = Booking.objects.filter(event__organiser=request.user).select_related('event', 'customer')
    confirmed_bookings_seats = (
        organiser_bookings.filter(status=BookingStatus.CONFIRMED).aggregate(
            total=Coalesce(Sum('seats_count'), 0)
        )['total']
    )

    context = {
        'total_events_created': total_events_created,
        'total_capacity': total_capacity,
        'available_seats': available_seats,
        'active_holds_seats': active_holds_seats,
        'confirmed_bookings_seats': confirmed_bookings_seats,
        'recent_events': organiser_events[:6],
        'recent_bookings': organiser_bookings.order_by('-created_at')[:6],
    }
    return render(request, 'dashboard/organiser_dashboard.html', context)


def custom_403(request, exception=None):
    return render(request, 'errors/403.html', status=403)


def custom_404(request, exception=None):
    return render(request, 'errors/404.html', status=404)


def custom_500(request):
    return render(request, 'errors/500.html', status=500)
