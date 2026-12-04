from django.utils import timezone

from bookings.models import HoldStatus, SeatHold


def navigation_context(request):
    """Provides role-appropriate active hold badge counts from PostgreSQL."""
    active_holds_count = 0
    if request.user.is_authenticated and getattr(request.user, 'is_customer', False):
        active_holds_count = SeatHold.objects.filter(
            customer=request.user,
            status=HoldStatus.ACTIVE,
            expires_at__gt=timezone.now(),
        ).count()

    return {
        'active_holds_badge_count': active_holds_count,
    }
