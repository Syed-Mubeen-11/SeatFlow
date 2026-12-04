from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class SeatFlowLoginForm(AuthenticationForm):
    """Email + password authentication form styled for SeatFlow."""

    username = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'you@example.com',
                'autocomplete': 'email',
                'autofocus': True,
            }
        ),
    )
    password = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'Enter your password',
                'autocomplete': 'current-password',
            }
        ),
    )


class SeatFlowRegisterForm(UserCreationForm):
    """Registration form allowing users to join as a Customer or Event Organiser."""

    full_name = forms.CharField(
        label='Full Name',
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'Aarav Mehta',
                'autocomplete': 'name',
            }
        ),
    )
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'you@example.com',
                'autocomplete': 'email',
            }
        ),
    )
    role = forms.ChoiceField(
        label='Account Type',
        choices=User.Role.choices,
        initial=User.Role.CUSTOMER,
        widget=forms.Select(attrs={'class': 'form-select sf-input', 'id': 'id_role'}),
        help_text='Choose Customer to discover and book events, or Organiser to host and manage events.',
    )
    organization_name = forms.CharField(
        label='Organisation Name (Optional)',
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'e.g., Sunset Live Productions',
            }
        ),
    )
    password1 = forms.CharField(
        label='Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'Create a strong password',
                'autocomplete': 'new-password',
            }
        ),
    )
    password2 = forms.CharField(
        label='Confirm Password',
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'form-control sf-input',
                'placeholder': 'Repeat your password',
                'autocomplete': 'new-password',
            }
        ),
    )

    class Meta:
        model = User
        fields = ('full_name', 'email', 'role', 'organization_name')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email


class UserSettingsForm(forms.ModelForm):
    """Profile update form. Role is intentionally excluded to prevent client-side escalation."""

    class Meta:
        model = User
        fields = ('full_name', 'organization_name', 'phone')
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control sf-input'}),
            'organization_name': forms.TextInput(
                attrs={'class': 'form-control sf-input', 'placeholder': 'Optional organisation or brand name'}
            ),
            'phone': forms.TextInput(
                attrs={'class': 'form-control sf-input', 'placeholder': '+91 98765 43210'}
            ),
        }
