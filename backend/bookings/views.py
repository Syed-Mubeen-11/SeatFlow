import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from accounts.models import User
from events.models import Event

from .models import Booking, BookingStatus, HoldStatus, SeatHold
from .services import (
    ReservationError,
    cancel_booking as cancel_booking_service,
    cancel_seat_hold as cancel_hold_service,
    confirm_seat_hold as confirm_hold_service,
    create_seat_hold as create_hold_service,
    expire_stale_holds,
)


def _get_or_create_hold_idempotency_key(request, hold_reference):
    """Store a stable client idempotency key per hold in session to guard form double-submits."""
    session_keys = request.session.setdefault('hold_idempotency_keys', {})
    if hold_reference not in session_keys:
        session_keys[hold_reference] = uuid.uuid4().hex
        request.session.modified = True
    return session_keys[hold_reference]


@role_required(User.Role.CUSTOMER)
@require_POST
def create_hold_view(request, slug):
    """Create a transactional temporary seat hold for an event."""
    event = get_object_or_404(Event, slug=slug)
    seats_raw = request.POST.get('seats_count', '1')

    try:
        hold = create_hold_service(
            customer=request.user,
            event_id=event.id,
            seats_count=seats_raw,
        )
        _get_or_create_hold_idempotency_key(request, hold.reference)
        messages.success(
            request,
            f'Hold {hold.reference} placed for {hold.seats_count} seat(s). '
            f'Please confirm before {timezone.localtime(hold.expires_at).strftime("%I:%M:%S %p")}.',
        )
    except ReservationError as exc:
        messages.error(request, str(exc))

    return redirect('events:detail', slug=event.slug)


@role_required(User.Role.CUSTOMER)
@require_POST
def confirm_hold_view(request, reference):
    """Confirm an active seat hold into a Booking using a required idempotency key."""
    idempotency_key = request.POST.get('idempotency_key', '').strip()
    next_url = request.POST.get('next')

    try:
        booking, created = confirm_hold_service(
            customer=request.user,
            hold_reference=reference,
            idempotency_key=idempotency_key,
        )
        if created:
            messages.success(
                request,
                f'Booking {booking.reference} confirmed for {booking.seats_count} seat(s)!',
            )
        else:
            messages.info(
                request,
                f'Booking {booking.reference} was already confirmed for this confirmation key.',
            )
        return redirect('bookings:detail', reference=booking.reference)
    except ReservationError as exc:
        messages.error(request, str(exc))
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        hold = SeatHold.objects.select_related('event').filter(reference=reference).first()
        if hold:
            return redirect('events:detail', slug=hold.event.slug)
        return redirect('bookings:active_holds')


@role_required(User.Role.CUSTOMER)
@require_POST
def cancel_hold_view(request, reference):
    """Cancel an active seat hold and immediately release held seats."""
    next_url = request.POST.get('next')

    try:
        hold, cancelled = cancel_hold_service(
            customer=request.user,
            hold_reference=reference,
        )
        if cancelled:
            messages.success(
                request,
                f'Hold {hold.reference} cancelled and {hold.seats_count} seat(s) released.',
            )
        else:
            messages.info(request, f'Hold {hold.reference} was already cancelled.')
    except ReservationError as exc:
        messages.error(request, str(exc))

    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    return redirect('bookings:active_holds')


@role_required(User.Role.CUSTOMER)
@require_POST
def cancel_booking_view(request, reference):
    """Cancel an eligible confirmed booking and release seats back to inventory."""
    next_url = request.POST.get('next')
    try:
        booking, cancelled = cancel_booking_service(
            customer=request.user,
            booking_reference=reference,
        )
        if cancelled:
            messages.success(
                request,
                f'Booking {booking.reference} has been cancelled and {booking.seats_count} seat(s) were released.',
            )
        else:
            messages.info(request, f'Booking {booking.reference} is already cancelled.')
    except ReservationError as exc:
        messages.error(request, str(exc))

    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(next_url)
    return redirect('bookings:detail', reference=reference)


@role_required(User.Role.CUSTOMER)
def my_bookings(request):
    """Customer reservation management page across active holds, confirmed bookings, expired, and cancelled."""
    status_filter = request.GET.get('status', 'ALL').upper()
    now = timezone.now()
    expire_stale_holds(now=now)

    holds = list(
        SeatHold.objects.filter(customer=request.user)
        .select_related('event', 'event__organiser')
        .order_by('-created_at')
    )
    bookings = list(
        Booking.objects.filter(customer=request.user)
        .select_related('event', 'event__organiser', 'seat_hold')
        .order_by('-created_at')
    )

    active_holds_list = []
    expired_holds_list = []
    cancelled_holds_list = []
    for hold in holds:
        hold.record_kind = 'hold'
        if hold.status == HoldStatus.ACTIVE and hold.expires_at > now:
            hold.idempotency_key = _get_or_create_hold_idempotency_key(request, hold.reference)
            active_holds_list.append(hold)
        elif hold.status == HoldStatus.EXPIRED or (hold.status == HoldStatus.ACTIVE and hold.expires_at <= now):
            expired_holds_list.append(hold)
        elif hold.status == HoldStatus.CANCELLED:
            cancelled_holds_list.append(hold)

    confirmed_bookings_list = []
    cancelled_bookings_list = []
    for booking in bookings:
        booking.record_kind = 'booking'
        if booking.status == BookingStatus.CONFIRMED:
            confirmed_bookings_list.append(booking)
        elif booking.status == BookingStatus.CANCELLED:
            cancelled_bookings_list.append(booking)

    cancelled_all = sorted(
        cancelled_bookings_list + cancelled_holds_list,
        key=lambda item: item.created_at,
        reverse=True,
    )
    all_reservations = sorted(
        active_holds_list + confirmed_bookings_list + expired_holds_list + cancelled_all,
        key=lambda item: item.created_at,
        reverse=True,
    )

    filter_map = {
        'HELD': active_holds_list,
        'CONFIRMED': confirmed_bookings_list,
        'EXPIRED': expired_holds_list,
        'CANCELLED': cancelled_all,
    }
    filtered_items = filter_map.get(status_filter, all_reservations)
    if status_filter not in filter_map:
        status_filter = 'ALL'

    context = {
        'bookings': filtered_items,
        'total_bookings_count': len(all_reservations),
        'active_holds': active_holds_list,
        'confirmed_bookings': confirmed_bookings_list,
        'expired_holds': expired_holds_list,
        'cancelled_bookings': cancelled_all,
        'status_filter': status_filter,
        'now': now,
    }
    return render(request, 'bookings/my_bookings.html', context)


@role_required(User.Role.CUSTOMER)
def active_holds(request):
    """Dedicated Active Holds view for customers with live countdown and confirm/cancel actions."""
    now = timezone.now()
    expire_stale_holds(now=now)

    holds = list(
        SeatHold.objects.filter(
            customer=request.user,
            status=HoldStatus.ACTIVE,
            expires_at__gt=now,
        )
        .select_related('event', 'event__organiser')
        .order_by('expires_at')
    )
    for hold in holds:
        hold.record_kind = 'hold'
        hold.idempotency_key = _get_or_create_hold_idempotency_key(request, hold.reference)

    return render(request, 'bookings/active_holds.html', {'holds': holds})


@login_required
def booking_detail(request, reference):
    """Detailed view of a single Booking, strictly scoped to its customer or event organiser."""
    booking = get_object_or_404(
        Booking.objects.select_related('event', 'event__organiser', 'customer', 'seat_hold'),
        reference=reference,
    )
    is_owner = booking.customer_id == request.user.id
    is_event_organiser = booking.event.organiser_id == request.user.id
    if not (is_owner or is_event_organiser):
        raise PermissionDenied('You do not have permission to view this booking.')

    return render(request, 'bookings/booking_detail.html', {'booking': booking})


@role_required(User.Role.ORGANISER)
def organiser_booking_overview(request):
    """Organiser booking overview scoped strictly to events owned by the logged-in organiser."""
    status_filter = request.GET.get('status', 'ALL').upper()
    query = request.GET.get('q', '').strip()
    now = timezone.now()
    expire_stale_holds(now=now)

    bookings_qs = (
        Booking.objects.filter(event__organiser=request.user)
        .select_related('event', 'customer')
        .order_by('-created_at')
    )
    holds_qs = (
        SeatHold.objects.filter(event__organiser=request.user, status=HoldStatus.ACTIVE, expires_at__gt=now)
        .select_related('event', 'customer')
        .order_by('expires_at')
    )

    if query:
        bookings_qs = bookings_qs.filter(
            Q(reference__icontains=query)
            | Q(event__title__icontains=query)
            | Q(customer__full_name__icontains=query)
            | Q(customer__email__icontains=query)
        )
        holds_qs = holds_qs.filter(
            Q(reference__icontains=query)
            | Q(event__title__icontains=query)
            | Q(customer__full_name__icontains=query)
            | Q(customer__email__icontains=query)
        )

    valid_statuses = {BookingStatus.CONFIRMED, BookingStatus.CANCELLED}
    if status_filter in valid_statuses:
        bookings_qs = bookings_qs.filter(status=status_filter)
    elif status_filter == 'HELD':
        bookings_qs = bookings_qs.none()
    else:
        status_filter = 'ALL'

    context = {
        'bookings': bookings_qs,
        'active_holds': holds_qs if status_filter in ('ALL', 'HELD') else [],
        'status_filter': status_filter,
        'search_query': query,
    }
    return render(request, 'bookings/organiser_overview.html', context)
