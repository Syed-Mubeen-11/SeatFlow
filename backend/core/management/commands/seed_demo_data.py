"""
Management command wrapper that delegates to database/seeds/demo_seed.py.
"""

import sys
from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Seed PostgreSQL with optional demonstration users, events, and reservations for UI preview.'

    def handle(self, *args, **options):
        root_str = str(settings.PROJECT_ROOT)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)

        from database.seeds.demo_seed import run_demo_seed

        run_demo_seed()
        self.stdout.write(self.style.SUCCESS('SeatFlow demo data seeded into PostgreSQL.'))
        self.stdout.write('  Customer demo login:  customer@seatflow.demo / SeatFlowDemo123!')
        self.stdout.write('  Organiser demo login: organiser@seatflow.demo / SeatFlowDemo123!')
