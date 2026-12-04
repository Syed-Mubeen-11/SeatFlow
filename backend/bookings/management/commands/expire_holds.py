import time

from django.core.management.base import BaseCommand

from bookings.services import expire_stale_holds


class Command(BaseCommand):
    help = 'Expire overdue active SeatHold records so stale holds release inventory.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--loop',
            action='store_true',
            help='Run continuously as a background expiry worker.',
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=30,
            help='Polling interval in seconds when --loop is enabled (default: 30).',
        )

    def handle(self, *args, **options):
        if not options['loop']:
            expired_count = expire_stale_holds()
            self.stdout.write(
                self.style.SUCCESS(f'Expired {expired_count} overdue seat hold(s).')
            )
            return

        interval = max(1, options['interval'])
        self.stdout.write(
            self.style.SUCCESS(f'Starting SeatFlow hold expiry worker (every {interval}s)...')
        )
        try:
            while True:
                expired_count = expire_stale_holds()
                if expired_count:
                    self.stdout.write(f'Expired {expired_count} overdue seat hold(s).')
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write('Hold expiry worker stopped.')
