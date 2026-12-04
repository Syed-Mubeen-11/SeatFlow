from django.contrib import admin

from .models import Booking, SeatHold


@admin.register(SeatHold)
class SeatHoldAdmin(admin.ModelAdmin):
    list_display = ('reference', 'event', 'customer', 'seats_count', 'status', 'expires_at', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('reference', 'event__title', 'customer__email', 'customer__full_name')


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('reference', 'event', 'customer', 'seats_count', 'status', 'idempotency_key', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('reference', 'idempotency_key', 'event__title', 'customer__email', 'customer__full_name')
