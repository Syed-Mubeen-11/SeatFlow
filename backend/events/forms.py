from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import Event


class EventForm(forms.ModelForm):
    """Organiser form for creating and managing events with server-side validation."""

    class Meta:
        model = Event
        fields = (
            'title',
            'description',
            'category',
            'date',
            'start_time',
            'venue',
            'total_capacity',
            'image',
        )
        labels = {
            'title': 'Event Name',
            'description': 'Event Description',
            'category': 'Category',
            'date': 'Event Date',
            'start_time': 'Start Time',
            'venue': 'Venue',
            'total_capacity': 'Total Capacity',
            'image': 'Event Poster / Cover Image',
        }
        help_texts = {
            'title': 'Use a clear, memorable title attendees will recognise immediately.',
            'description': 'Describe the experience, schedule highlights, and what guests should expect.',
            'total_capacity': 'Must be a positive whole number. Capacity cannot drop below existing holds and bookings.',
            'image': 'Optional JPG/PNG/WebP cover photo. If omitted, SeatFlow assigns a curated category cover.',
        }
        widgets = {
            'title': forms.TextInput(
                attrs={'class': 'form-control sf-input', 'placeholder': 'e.g., Sunset Acoustic Sessions'}
            ),
            'description': forms.Textarea(
                attrs={
                    'class': 'form-control sf-input',
                    'rows': 4,
                    'placeholder': 'Share event details, agenda, speakers or artists, and entry notes...',
                }
            ),
            'category': forms.Select(attrs={'class': 'form-select sf-input'}),
            'date': forms.DateInput(attrs={'class': 'form-control sf-input', 'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'class': 'form-control sf-input', 'type': 'time'}),
            'venue': forms.TextInput(
                attrs={'class': 'form-control sf-input', 'placeholder': 'e.g., Grand Pavilion Hall, Bengaluru'}
            ),
            'total_capacity': forms.NumberInput(
                attrs={'class': 'form-control sf-input', 'min': 1, 'step': 1, 'placeholder': '250'}
            ),
            'image': forms.ClearableFileInput(attrs={'class': 'form-control sf-input', 'accept': 'image/*'}),
        }

    def clean_total_capacity(self):
        capacity = self.cleaned_data.get('total_capacity')
        if capacity is None or capacity < 1:
            raise ValidationError('Total capacity must be a positive integer of at least 1 seat.')

        if self.instance and self.instance.pk:
            committed = self.instance.confirmed_seats + self.instance.active_held_seats
            if capacity < committed:
                raise ValidationError(
                    f'Capacity cannot be reduced below {committed} because {committed} seat(s) '
                    f'are currently confirmed or temporarily held.'
                )
        return capacity

    def clean_date(self):
        event_date = self.cleaned_data.get('date')
        if event_date and not self.instance.pk and event_date < timezone.localdate():
            raise ValidationError('Please select today or a future date for a new event.')
        return event_date
