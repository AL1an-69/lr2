from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from booking.models import Equipment, Reservation


class ReservationAPITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.user = users.objects.create_user(username='api-owner')
        cls.other = users.objects.create_user(username='api-other')
        equipment = Equipment.objects.create(name='Камера', inventory_number='API-001')
        start = timezone.make_aware(datetime(2026, 11, 12, 9))
        cls.row = Reservation.objects.create(
            user=cls.user, equipment=equipment, start=start, end=start + timedelta(hours=1),
            purpose='Моя бронь',
        )
        cls.foreign = Reservation.objects.create(
            user=cls.other, equipment=equipment, start=start + timedelta(hours=1),
            end=start + timedelta(hours=2), purpose='Чужая бронь',
        )

    def setUp(self):
        self.url = reverse('booking:reservation_api')

    def test_anonymous_get_is_denied(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(set(response.json()), {'detail'})

    def test_authenticated_response_has_json_fields_and_types(self):
        self.client.force_login(self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], 'application/json')
        rows = response.json()
        self.assertIsInstance(rows, list)
        self.assertEqual(rows[0], {'id': self.row.pk, 'purpose': 'Моя бронь', 'confirmed': True})
        self.assertIs(rows[0]['confirmed'], True)

    def test_authenticated_response_excludes_foreign_reservations(self):
        self.client.force_login(self.user)
        rows = self.client.get(self.url).json()
        self.assertEqual([row['id'] for row in rows], [self.row.pk])
        self.assertNotIn(self.foreign.pk, [row['id'] for row in rows])

    def test_user_without_reservations_gets_empty_array(self):
        user = get_user_model().objects.create_user(username='api-empty')
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_post_is_not_supported(self):
        self.client.force_login(self.user)
        before = Reservation.objects.count()
        self.assertEqual(self.client.post(self.url, {'purpose': 'Попытка записи'}).status_code, 405)
        self.assertEqual(Reservation.objects.count(), before)
