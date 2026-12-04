from django.contrib import admin

from .models import Event


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'date', 'start_time', 'venue', 'total_capacity', 'organiser')
    list_filter = ('category', 'date')
    search_fields = ('title', 'venue', 'organiser__email', 'organiser__full_name')
    prepopulated_fields = {'slug': ('title',)}
