from datetime import date, time, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, BookingStatus, HoldStatus, SeatHold
from events.models import Event, EventCategory


class SeatFlowCoreTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            email='cust@example.com',
            password='StrongPassword123!',
            full_name='Maya Customer',
            role=User.Role.CUSTOMER,
        )
        self.other_customer = User.objects.create_user(
            email='othercust@example.com',
            password='StrongPassword123!',
            full_name='Other Customer',
            role=User.Role.CUSTOMER,
        )
        self.organiser = User.objects.create_user(
            email='org@example.com',
            password='StrongPassword123!',
            full_name='Ananya Organiser',
            role=User.Role.ORGANISER,
            organization_name='Sunset Live',
        )
        self.other_organiser = User.objects.create_user(
            email='otherorg@example.com',
            password='StrongPassword123!',
            full_name='Other Organiser',
            role=User.Role.ORGANISER,
        )
        self.event = Event.objects.create(
            organiser=self.organiser,
            title='Sunset Acoustic Gala',
            description='Live evening performance.',
            category=EventCategory.MUSIC,
            date=date.today() + timedelta(days=5),
            start_time=time(19, 0),
            venue='Main Courtyard',
            total_capacity=50,
        )
        self.booking = Booking.objects.create(
            reference='SF-TEST-001',
            event=self.event,
            customer=self.customer,
            seats_count=4,
            status=BookingStatus.CONFIRMED,
            idempotency_key='test-init-key-001',
        )

    def test_anonymous_explore_renders_and_has_theme_tokens(self):
        resp = self.client.get(reverse('events:explore'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Sunset Acoustic Gala')
        self.assertContains(resp, 'data-theme-toggle')
        self.assertContains(resp, 'seatflow-theme')

    def test_customer_cannot_access_organiser_create_event(self):
        self.client.force_login(self.customer)
        resp = self.client.get(reverse('events:create'))
        self.assertEqual(resp.status_code, 403)

    def test_organiser_cannot_manage_other_organisers_event(self):
        self.client.force_login(self.other_organiser)
        resp = self.client.get(reverse('events:manage_detail', args=[self.event.slug]))
        self.assertEqual(resp.status_code, 403)

    def test_organiser_cannot_reduce_capacity_below_committed_seats(self):
        SeatHold.objects.create(
            event=self.event,
            customer=self.other_customer,
            seats_count=3,
            status=HoldStatus.ACTIVE,
            expires_at=timezone.now() + timedelta(minutes=2),
        )
        self.client.force_login(self.organiser)
        resp = self.client.post(
            reverse('events:manage_detail', args=[self.event.slug]),
            data={
                'title': self.event.title,
                'description': self.event.description,
                'category': self.event.category,
                'date': self.event.date.isoformat(),
                'start_time': '19:00',
                'venue': self.event.venue,
                'total_capacity': 6,  # Less than 4 confirmed + 3 active held = 7
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Capacity cannot be reduced below 7')
        self.event.refresh_from_db()
        self.assertEqual(self.event.total_capacity, 50)

    def test_booking_detail_restricted_to_owner_or_event_organiser(self):
        self.client.force_login(self.other_customer)
        resp = self.client.get(reverse('bookings:detail', args=[self.booking.reference]))
        self.assertEqual(resp.status_code, 403)

        self.client.force_login(self.customer)
        resp_owner = self.client.get(reverse('bookings:detail', args=[self.booking.reference]))
        self.assertEqual(resp_owner.status_code, 200)

        self.client.force_login(self.organiser)
        resp_org = self.client.get(reverse('bookings:detail', args=[self.booking.reference]))
        self.assertEqual(resp_org.status_code, 200)

    def test_dashboards_render_for_respective_roles(self):
        self.client.force_login(self.customer)
        cust_resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(cust_resp.status_code, 200)
        self.assertContains(cust_resp, 'Welcome back!')

        self.client.force_login(self.organiser)
        org_resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(org_resp.status_code, 200)
        self.assertContains(org_resp, 'Organiser Dashboard')

    def test_custom_404_page(self):
        resp = self.client.get('/nonexistent-seatflow-page/')
        self.assertEqual(resp.status_code, 404)
        self.assertContains(resp, 'HTTP 404', status_code=404)

    def test_full_customer_journey_integration(self):
        # 1. Register as Customer
        reg_resp = self.client.post(
            reverse('accounts:register'),
            data={
                'full_name': 'Journey Customer',
                'email': 'journey.cust@example.com',
                'role': User.Role.CUSTOMER,
                'password1': 'SeatFlowStrong!2026',
                'password2': 'SeatFlowStrong!2026',
            },
            follow=True,
        )
        self.assertEqual(reg_resp.status_code, 200)
        self.assertContains(reg_resp, 'Welcome back!')

        # 2. Logout & Login
        self.client.post(reverse('accounts:logout'))
        login_resp = self.client.post(
            reverse('accounts:login'),
            data={'username': 'journey.cust@example.com', 'password': 'SeatFlowStrong!2026'},
            follow=True,
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertContains(login_resp, 'Welcome back!')

        # 3. Explore Events -> Event Details
        explore_resp = self.client.get(reverse('events:explore'))
        self.assertEqual(explore_resp.status_code, 200)
        self.assertContains(explore_resp, 'Live evening performance.')

        detail_resp = self.client.get(reverse('events:detail', args=[self.event.slug]))
        self.assertEqual(detail_resp.status_code, 200)

        # 4. Hold Seats (50 capacity - 4 existing booking = 46 available)
        hold_resp = self.client.post(
            reverse('bookings:create_hold', args=[self.event.slug]),
            data={'seats_count': 3},
            follow=True,
        )
        self.assertEqual(hold_resp.status_code, 200)
        hold = SeatHold.objects.get(event=self.event, customer__email='journey.cust@example.com')
        self.assertEqual(hold.seats_count, 3)

        # Availability JSON reflects 43 available seats
        avail_resp = self.client.get(reverse('events:availability_json', args=[self.event.slug]))
        self.assertEqual(avail_resp.status_code, 200)
        self.assertEqual(avail_resp.json()['available_seats'], 43)
        self.assertEqual(avail_resp.json()['active_held_seats'], 3)

        # 5. Active Holds page displays hold & countdown timestamp
        holds_page = self.client.get(reverse('bookings:active_holds'))
        self.assertEqual(holds_page.status_code, 200)
        self.assertContains(holds_page, hold.reference)
        self.assertContains(holds_page, 'data-expires-at=')

        # 6. Confirm Booking with client idempotency key (+ replay check)
        confirm_url = reverse('bookings:confirm_hold', args=[hold.reference])
        confirm_resp = self.client.post(
            confirm_url,
            data={'idempotency_key': 'e2e-cust-idem-001'},
            follow=True,
        )
        self.assertEqual(confirm_resp.status_code, 200)
        new_booking = Booking.objects.get(seat_hold=hold)
        self.assertContains(confirm_resp, new_booking.reference)

        replay_resp = self.client.post(
            confirm_url,
            data={'idempotency_key': 'e2e-cust-idem-001'},
            follow=True,
        )
        self.assertEqual(replay_resp.status_code, 200)
        self.assertEqual(Booking.objects.filter(seat_hold=hold).count(), 1)

        # 7. View My Bookings & Cancel Booking
        my_bookings_resp = self.client.get(reverse('bookings:my_bookings'))
        self.assertEqual(my_bookings_resp.status_code, 200)
        self.assertContains(my_bookings_resp, new_booking.reference)

        cancel_resp = self.client.post(
            reverse('bookings:cancel_booking', args=[new_booking.reference]),
            data={'next': reverse('bookings:my_bookings')},
            follow=True,
        )
        self.assertEqual(cancel_resp.status_code, 200)
        new_booking.refresh_from_db()
        self.assertEqual(new_booking.status, BookingStatus.CANCELLED)

        avail_after = self.client.get(reverse('events:availability_json', args=[self.event.slug])).json()
        self.assertEqual(avail_after['available_seats'], 46)

    def test_full_organiser_journey_integration(self):
        # 1. Register as Organiser
        reg_resp = self.client.post(
            reverse('accounts:register'),
            data={
                'full_name': 'Journey Organiser',
                'email': 'journey.org@example.com',
                'role': User.Role.ORGANISER,
                'organization_name': 'Sunset Horizon Events',
                'password1': 'SeatFlowStrong!2026',
                'password2': 'SeatFlowStrong!2026',
            },
            follow=True,
        )
        self.assertEqual(reg_resp.status_code, 200)
        self.assertContains(reg_resp, 'Organiser Dashboard')

        # 2. Create Event
        future_date = (date.today() + timedelta(days=15)).isoformat()
        create_resp = self.client.post(
            reverse('events:create'),
            data={
                'title': 'Horizon Design Summit',
                'description': 'Annual SaaS & UI craftsmanship summit.',
                'category': EventCategory.CONFERENCES,
                'date': future_date,
                'start_time': '10:30',
                'venue': 'Glass Pavilion',
                'total_capacity': 120,
            },
            follow=True,
        )
        self.assertEqual(create_resp.status_code, 200)
        created_event = Event.objects.get(title='Horizon Design Summit')
        self.assertContains(create_resp, 'Horizon Design Summit')

        # 3. Edit / Manage Event
        edit_resp = self.client.post(
            reverse('events:manage_detail', args=[created_event.slug]),
            data={
                'title': 'Horizon Design Summit',
                'description': 'Updated summit details.',
                'category': EventCategory.CONFERENCES,
                'date': future_date,
                'start_time': '10:30',
                'venue': 'Glass Pavilion Hall B',
                'total_capacity': 150,
            },
            follow=True,
        )
        self.assertEqual(edit_resp.status_code, 200)
        created_event.refresh_from_db()
        self.assertEqual(created_event.total_capacity, 150)
        self.assertEqual(created_event.venue, 'Glass Pavilion Hall B')

        # 4. Organiser Dashboard & Availability & Booking Overview
        dash_resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'Available Seats')
        self.assertContains(dash_resp, '150')

        overview_resp = self.client.get(reverse('bookings:organiser_overview'))
        self.assertEqual(overview_resp.status_code, 200)
        # Should NOT expose self.booking belonging to self.organiser
        self.assertNotContains(overview_resp, self.booking.reference)
