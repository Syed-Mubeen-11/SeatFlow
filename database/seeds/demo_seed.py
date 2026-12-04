"""
Optional demonstration data seeder for visual preview during development.
Isolated under database/seeds/ so demonstration data stays separate from
production views and business logic.
"""

from datetime import time, timedelta

from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, BookingStatus, HoldStatus, SeatHold
from events.models import Event, EventCategory


def run_demo_seed():
    organiser_1, created = User.objects.get_or_create(
        email='organiser@seatflow.demo',
        defaults={
            'full_name': 'Ananya Rao',
            'role': User.Role.ORGANISER,
            'organization_name': 'Sunset Live Productions',
            'phone': '+91 98450 11223',
        },
    )
    if created:
        organiser_1.set_password('SeatFlowDemo123!')
        organiser_1.save()

    organiser_2, created = User.objects.get_or_create(
        email='studio@seatflow.demo',
        defaults={
            'full_name': 'Rohan Kulkarni',
            'role': User.Role.ORGANISER,
            'organization_name': 'Apex Summit Guild',
        },
    )
    if created:
        organiser_2.set_password('SeatFlowDemo123!')
        organiser_2.save()

    customer_1, created = User.objects.get_or_create(
        email='customer@seatflow.demo',
        defaults={
            'full_name': 'Maya Nair',
            'role': User.Role.CUSTOMER,
            'phone': '+91 99001 44556',
        },
    )
    if created:
        customer_1.set_password('SeatFlowDemo123!')
        customer_1.save()

    customer_2, created = User.objects.get_or_create(
        email='alex@seatflow.demo',
        defaults={
            'full_name': 'Alex Rivera',
            'role': User.Role.CUSTOMER,
        },
    )
    if created:
        customer_2.set_password('SeatFlowDemo123!')
        customer_2.save()

    today = timezone.localdate()
    sample_events = [
        {
            'organiser': organiser_1,
            'title': 'Sunset Acoustic Sessions: Courtyard Live',
            'slug': 'sunset-acoustic-sessions-courtyard-live',
            'category': EventCategory.MUSIC,
            'date': today + timedelta(days=3),
            'start_time': time(18, 30),
            'venue': 'Indiranagar Amphitheatre, Bengaluru',
            'total_capacity': 180,
            'description': (
                'An intimate evening of unplugged indie-folk and acoustic ensemble performances '
                'under warm golden-hour amphitheatre lighting. Doors open 30 minutes prior.'
            ),
        },
        {
            'organiser': organiser_1,
            'title': 'Distributed Systems & Cloud Scale Summit',
            'slug': 'distributed-systems-cloud-scale-summit',
            'category': EventCategory.TECHNOLOGY,
            'date': today + timedelta(days=6),
            'start_time': time(9, 30),
            'venue': 'Conrad Innovation Auditorium, Bengaluru',
            'total_capacity': 320,
            'description': (
                'Deep-dive engineering keynotes covering PostgreSQL concurrency, idempotent '
                'booking architectures, resilient queues, and high-throughput API design.'
            ),
        },
        {
            'organiser': organiser_1,
            'title': 'Product Design Systems & Prototyping Lab',
            'slug': 'product-design-systems-prototyping-lab',
            'category': EventCategory.WORKSHOPS,
            'date': today + timedelta(days=10),
            'start_time': time(14, 0),
            'venue': 'Atelier Studio Loft, Koramangala',
            'total_capacity': 45,
            'description': (
                'Hands-on afternoon workshop exploring design tokens, accessible theme switching, '
                'and rapid component architecture with practical studio exercises.'
            ),
        },
        {
            'organiser': organiser_1,
            'title': 'Modern Database Architecture Masterclass',
            'slug': 'modern-database-architecture-masterclass',
            'category': EventCategory.EDUCATION,
            'date': today + timedelta(days=14),
            'start_time': time(17, 0),
            'venue': 'Deccan Lecture Hall B, Hyderabad',
            'total_capacity': 140,
            'description': (
                'University-style evening seminar examining row-level locking, transaction isolation, '
                'and real-world seat inventory modeling in relational databases.'
            ),
        },
        {
            'organiser': organiser_1,
            'title': 'Twilight Invitational Tennis & Athletics Cup',
            'slug': 'twilight-invitational-tennis-athletics-cup',
            'category': EventCategory.SPORTS,
            'date': today + timedelta(days=20),
            'start_time': time(17, 30),
            'venue': 'Kanteerava Centre Court Arena',
            'total_capacity': 500,
            'description': (
                'Championship evening showcase featuring singles exhibition matches and sprint finals '
                'with reserved courtside and upper-tier stadium seating.'
            ),
        },
        {
            'organiser': organiser_2,
            'title': 'Founders & Product Leaders Forum 2026',
            'slug': 'founders-product-leaders-forum-2026',
            'category': EventCategory.CONFERENCES,
            'date': today + timedelta(days=25),
            'start_time': time(10, 0),
            'venue': 'Skyline Glass Convention Centre, Mumbai',
            'total_capacity': 240,
            'description': (
                'Executive panels, curated roundtable sessions, and sunset networking overlooking '
                'the skyline for SaaS founders and engineering leaders.'
            ),
        },
    ]

    events_map = {}
    for item in sample_events:
        event, _ = Event.objects.get_or_create(slug=item['slug'], defaults=item)
        events_map[item['slug']] = event

    now = timezone.now()
    sample_holds = [
        {
            'reference': 'HLD-DEMO-101',
            'event': events_map['sunset-acoustic-sessions-courtyard-live'],
            'customer': customer_1,
            'seats_count': 2,
            'status': HoldStatus.ACTIVE,
            'expires_at': now + timedelta(minutes=10),
        },
        {
            'reference': 'HLD-DEMO-309',
            'event': events_map['product-design-systems-prototyping-lab'],
            'customer': customer_1,
            'seats_count': 1,
            'status': HoldStatus.EXPIRED,
            'expires_at': now - timedelta(hours=2),
        },
    ]

    for h_data in sample_holds:
        SeatHold.objects.get_or_create(reference=h_data['reference'], defaults=h_data)

    sample_bookings = [
        {
            'reference': 'SF-DEMO-C204',
            'event': events_map['distributed-systems-cloud-scale-summit'],
            'customer': customer_1,
            'seats_count': 3,
            'status': BookingStatus.CONFIRMED,
            'idempotency_key': 'demo-key-c204',
        },
        {
            'reference': 'SF-DEMO-X412',
            'event': events_map['modern-database-architecture-masterclass'],
            'customer': customer_1,
            'seats_count': 2,
            'status': BookingStatus.CANCELLED,
            'idempotency_key': 'demo-key-x412',
            'cancelled_at': now - timedelta(hours=1),
        },
        {
            'reference': 'SF-DEMO-C515',
            'event': events_map['product-design-systems-prototyping-lab'],
            'customer': customer_2,
            'seats_count': 36,
            'status': BookingStatus.CONFIRMED,
            'idempotency_key': 'demo-key-c515',
        },
        {
            'reference': 'SF-DEMO-C618',
            'event': events_map['founders-product-leaders-forum-2026'],
            'customer': customer_2,
            'seats_count': 45,
            'status': BookingStatus.CONFIRMED,
            'idempotency_key': 'demo-key-c618',
        },
    ]

    for b_data in sample_bookings:
        Booking.objects.get_or_create(reference=b_data['reference'], defaults=b_data)
