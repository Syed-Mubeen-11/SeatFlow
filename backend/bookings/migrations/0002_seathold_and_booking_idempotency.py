import bookings.models
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


def migrate_legacy_bookings_to_holds(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    SeatHold = apps.get_model('bookings', 'SeatHold')

    for booking in Booking.objects.all():
        if booking.status in ('HELD', 'EXPIRED'):
            hold_status = 'ACTIVE' if booking.status == 'HELD' else 'EXPIRED'
            SeatHold.objects.create(
                reference=f'HLD-{booking.reference[-8:]}',
                customer_id=booking.customer_id,
                event_id=booking.event_id,
                seats_count=booking.seats_count,
                expires_at=booking.expires_at or timezone.now(),
                status=hold_status,
            )
            booking.delete()
        else:
            booking.idempotency_key = f'legacy-{booking.reference}'
            if booking.status == 'CANCELLED' and not booking.cancelled_at:
                booking.cancelled_at = booking.updated_at or timezone.now()
            booking.save(update_fields=['idempotency_key', 'cancelled_at'])


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0001_initial'),
        ('events', '0002_event_indexes_and_constraints'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='SeatHold',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('reference', models.CharField(default=bookings.models.generate_hold_reference, max_length=24, unique=True)),
                ('seats_count', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ('expires_at', models.DateTimeField()),
                ('status', models.CharField(choices=[('ACTIVE', 'Temporarily Held'), ('CONFIRMED', 'Confirmed'), ('EXPIRED', 'Expired'), ('CANCELLED', 'Cancelled')], default='ACTIVE', max_length=20)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('customer', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='seat_holds', to=settings.AUTH_USER_MODEL)),
                ('event', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='seat_holds', to='events.event')),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='seathold',
            index=models.Index(fields=['event', 'status', 'expires_at'], name='hold_event_status_exp_idx'),
        ),
        migrations.AddIndex(
            model_name='seathold',
            index=models.Index(fields=['customer', 'status', 'expires_at'], name='hold_cust_status_exp_idx'),
        ),
        migrations.AddIndex(
            model_name='seathold',
            index=models.Index(fields=['status', 'expires_at'], name='hold_status_exp_idx'),
        ),
        migrations.AddConstraint(
            model_name='seathold',
            constraint=models.CheckConstraint(
                condition=models.Q(('seats_count__gte', 1)),
                name='seathold_seats_positive',
            ),
        ),
        migrations.AddField(
            model_name='booking',
            name='cancelled_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='booking',
            name='idempotency_key',
            field=models.CharField(default='', max_length=128),
        ),
        migrations.AddField(
            model_name='booking',
            name='seat_hold',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='booking',
                to='bookings.seathold',
            ),
        ),
        migrations.RunPython(migrate_legacy_bookings_to_holds, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='booking',
            name='idempotency_key',
            field=models.CharField(max_length=128),
        ),
        migrations.AlterField(
            model_name='booking',
            name='status',
            field=models.CharField(
                choices=[('CONFIRMED', 'Confirmed'), ('CANCELLED', 'Cancelled')],
                default='CONFIRMED',
                max_length=20,
            ),
        ),
        migrations.RemoveField(
            model_name='booking',
            name='expires_at',
        ),
        migrations.AddIndex(
            model_name='booking',
            index=models.Index(fields=['event', 'status'], name='booking_event_status_idx'),
        ),
        migrations.AddIndex(
            model_name='booking',
            index=models.Index(fields=['customer', 'status'], name='booking_cust_status_idx'),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.UniqueConstraint(
                fields=('customer', 'event', 'idempotency_key'),
                name='uniq_booking_customer_event_idempotency',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=models.Q(('seats_count__gte', 1)),
                name='booking_seats_positive',
            ),
        ),
        migrations.AddConstraint(
            model_name='booking',
            constraint=models.CheckConstraint(
                condition=models.Q(('idempotency_key', ''), _negated=True),
                name='booking_idempotency_non_empty',
            ),
        ),
    ]
