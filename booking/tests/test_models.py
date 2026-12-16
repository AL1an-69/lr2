from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from booking.models import Equipment, Reservation


class ReservationModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username='model-owner')
        cls.device = Equipment.objects.create(name='Ноутбук', inventory_number='NB-001')
        cls.start = timezone.make_aware(datetime(2026, 11, 10, 10))
        cls.end = cls.start + timedelta(hours=2)

    def save_reservation(self, start, end):
        item = Reservation(
            equipment=self.device, user=self.user, start=start, end=end, purpose='Лекция',
        )
        item.full_clean()
        item.save()
        return item

    def test_valid_reservation_is_saved(self):
        item = self.save_reservation(self.start, self.end)
        self.assertTrue(Reservation.objects.filter(pk=item.pk, user=self.user).exists())

    def test_overlapping_reservation_is_rejected(self):
        self.save_reservation(self.start, self.end)
        with self.assertRaisesMessage(ValidationError, 'уже забронировано'):
            self.save_reservation(self.start + timedelta(minutes=30), self.end + timedelta(minutes=30))
        self.assertEqual(Reservation.objects.count(), 1)

    def test_touching_intervals_are_allowed(self):
        self.save_reservation(self.start, self.end)
        self.save_reservation(self.end, self.end + timedelta(hours=1))
        self.assertEqual(Reservation.objects.count(), 2)

    def test_zero_duration_is_rejected(self):
        with self.assertRaises(ValidationError) as error:
            self.save_reservation(self.start, self.start)
        self.assertIn('end', error.exception.message_dict)
        self.assertFalse(Reservation.objects.exists())
