from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from booking.models import Equipment, Reservation


class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.owner = users.objects.create_user(username='owner')
        cls.other = users.objects.create_user(username='other')
        cls.admin = users.objects.create_superuser(username='admin')
        cls.projector = Equipment.objects.create(name='Проектор', inventory_number='AV-101')
        cls.camera = Equipment.objects.create(name='Камера', inventory_number='AV-102')
        cls.offline = Equipment.objects.create(name='Ноутбук', inventory_number='IT-103', is_active=False)

    def setUp(self):
        self.client.force_login(self.owner)

    def data(self, equipment=None, start='2026-12-20T10:00', end='2026-12-20T11:00', purpose='Семинар'):
        return {'equipment': (equipment or self.projector).pk, 'start': start, 'end': end, 'purpose': purpose}

    def create(self, **kwargs):
        return self.client.post(reverse('booking:create'), self.data(**kwargs))

    def action(self, name, item):
        return reverse(f'booking:{name}', args=[item.pk])

    def test_create_and_catalog(self):
        self.assertContains(self.client.get(reverse('booking:catalog')), 'AV-101')
        self.assertEqual(self.create().status_code, 302)
        item = Reservation.objects.get()
        self.assertEqual(item.user, self.owner)
        self.assertTrue(item.confirmed)
        self.assertContains(self.client.get(reverse('booking:list')), 'Семинар')

    def test_invalid_times_and_inactive_equipment(self):
        for start in ('2026-12-20T11:00', '2026-12-20T12:00'):
            self.assertContains(self.create(start=start), 'Окончание должно быть позже начала.')
        self.assertContains(self.create(equipment=self.offline), 'Выберите корректный вариант')
        self.assertFalse(Reservation.objects.exists())

    def test_overlap_across_owners_and_adjacent_periods(self):
        self.create()
        self.client.force_login(self.other)
        response = self.create(start='2026-12-20T10:30', end='2026-12-20T11:30')
        self.assertContains(response, 'Выбранное оборудование уже забронировано')
        self.assertEqual(Reservation.objects.count(), 1)
        self.assertEqual(self.create(equipment=self.camera).status_code, 302)
        self.assertEqual(self.create(start='2026-12-20T11:00', end='2026-12-20T12:00').status_code, 302)
        self.assertEqual(Reservation.objects.count(), 3)

    def test_edit_own_and_reject_conflicting_edit(self):
        self.create()
        item = Reservation.objects.get()
        self.assertEqual(self.client.post(self.action('edit', item), self.data(purpose='Практикум')).status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.purpose, 'Практикум')
        self.create(start='2026-12-20T11:00', end='2026-12-20T12:00')
        self.assertContains(
            self.client.post(self.action('edit', item), self.data(end='2026-12-20T11:30')),
            'Выбранное оборудование уже забронировано',
        )
        self.assertEqual(Reservation.objects.get(pk=item.pk).end, item.end)

    def test_forbidden_foreign_actions(self):
        self.create()
        item = Reservation.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.action('edit', item)).status_code, 404)
        for action in ('edit', 'cancel', 'delete'):
            self.assertEqual(self.client.post(self.action(action, item), self.data()).status_code, 404)
        item.refresh_from_db()
        self.assertTrue(item.confirmed)

    def test_cancel_keeps_history_and_releases_interval(self):
        self.create()
        item = Reservation.objects.get()
        self.assertEqual(self.client.get(self.action('cancel', item)).status_code, 405)
        self.assertEqual(self.client.post(self.action('cancel', item)).status_code, 302)
        item.refresh_from_db()
        self.assertFalse(item.confirmed)
        self.assertIsNotNone(item.cancelled_at)
        self.assertContains(self.client.get(reverse('booking:list')), 'Отменено')
        self.assertEqual(self.client.get(self.action('edit', item)).status_code, 404)
        self.assertEqual(self.client.post(self.action('delete', item)).status_code, 404)
        self.assertEqual(self.create().status_code, 302)
        self.assertEqual(Reservation.objects.count(), 2)

    def test_filters_preserve_ownership(self):
        self.create(purpose='Мой проектор')
        self.create(equipment=self.camera, purpose='Моя камера')
        self.client.force_login(self.other)
        self.create(start='2026-12-20T11:00', end='2026-12-20T12:00', purpose='Чужой проектор')
        self.client.force_login(self.owner)
        page = self.client.get(reverse('booking:list'), {'equipment': self.projector.pk, 'date': '2026-12-20'})
        self.assertContains(page, 'Мой проектор')
        self.assertNotContains(page, 'Моя камера')
        self.assertNotContains(page, 'Чужой проектор')
        self.assertContains(self.client.get(reverse('booking:list'), {'date': '2026-12-21'}), 'условиям нет')
        self.assertContains(self.client.get(reverse('booking:list'), {'date': 'bad'}), 'правильную дату')

    def test_delete_requires_post_and_csrf(self):
        self.create()
        item = Reservation.objects.get()
        self.assertEqual(self.client.get(self.action('delete', item)).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        self.assertEqual(strict.post(self.action('delete', item)).status_code, 403)
        self.assertEqual(strict.post(self.action('cancel', item)).status_code, 403)
        self.assertEqual(self.client.post(self.action('delete', item)).status_code, 302)
        self.assertFalse(Reservation.objects.exists())

    def test_admin_search_filter_and_conflict(self):
        self.create()
        self.client.force_login(self.admin)
        equipment = reverse('admin:booking_equipment_changelist')
        self.assertContains(self.client.get(equipment, {'q': 'AV-101'}), 'Проектор')
        self.assertNotContains(self.client.get(equipment, {'is_active__exact': '0'}), 'AV-101')
        form = {**self.data(), 'user': self.admin.pk, 'confirmed': 'on'}
        for field in ('start', 'end'):
            date, time = form.pop(field).split('T')
            form[f'{field}_0'], form[f'{field}_1'] = date, time
        response = self.client.post(reverse('admin:booking_reservation_add'), form)
        self.assertContains(response, 'Выбранное оборудование уже забронировано')
        self.assertEqual(Reservation.objects.count(), 1)

    def test_owner_can_open_edit_form_with_saved_purpose(self):
        self.create()
        item = Reservation.objects.get()
        response = self.client.get(self.action('edit', item))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['form'].initial['purpose'], item.purpose)

    def test_repeated_cancellation_is_idempotent(self):
        self.create()
        item = Reservation.objects.get()
        url = self.action('cancel', item)
        self.assertEqual(self.client.post(url).status_code, 302)
        item.refresh_from_db()
        first_timestamp = item.cancelled_at
        self.assertIsNotNone(first_timestamp)
        self.assertEqual(self.client.post(url).status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.cancelled_at, first_timestamp)
        self.assertFalse(item.confirmed)
        self.assertEqual(Reservation.objects.count(), 1)

    def test_foreign_cancel_preserves_original_record_and_interval(self):
        self.create()
        item = Reservation.objects.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.action('cancel', item)).status_code, 404)
        item.refresh_from_db()
        self.assertIsNone(item.cancelled_at)
        self.assertTrue(item.confirmed)
        self.assertContains(self.create(), 'уже забронировано')
        self.assertEqual(Reservation.objects.count(), 1)

    def test_date_filter_excludes_other_days_and_owners(self):
        self.create(purpose='Мой сегодня')
        self.create(start='2026-12-21T10:00', end='2026-12-21T11:00', purpose='Мой завтра')
        self.client.force_login(self.other)
        self.create(equipment=self.camera, purpose='Чужой сегодня')
        self.client.force_login(self.owner)
        response = self.client.get(reverse('booking:list'), {'date': '2026-12-20'})
        self.assertContains(response, 'Мой сегодня')
        self.assertNotContains(response, 'Мой завтра')
        self.assertNotContains(response, 'Чужой сегодня')
        self.assertEqual(len(response.context['items']), 1)

    def test_equipment_filter_counts_only_matching_owned_rows(self):
        self.create(purpose='Мой проектор')
        self.create(equipment=self.camera, purpose='Моя камера')
        self.client.force_login(self.other)
        self.create(start='2026-12-21T10:00', end='2026-12-21T11:00', purpose='Чужой проектор')
        self.client.force_login(self.owner)
        response = self.client.get(reverse('booking:list'), {'equipment': self.projector.pk})
        self.assertEqual(
            [record.purpose for record in response.context['items']],
            ['Мой проектор'],
        )
        self.assertEqual(Reservation.objects.count(), 3)

    def test_invalid_interval_preserves_input_and_database(self):
        response = self.create(start='2026-12-20T12:00', end='2026-12-20T11:00', purpose='Попытка')
        self.assertContains(response, 'Окончание должно быть позже начала.')
        self.assertEqual(response.context['form']['purpose'].value(), 'Попытка')
        self.assertFalse(Reservation.objects.exists())

    def test_conflict_returns_form_error_and_does_not_insert(self):
        self.create(purpose='Сохранено')
        response = self.create(start='2026-12-20T10:30', end='2026-12-20T11:30', purpose='Конфликт')
        self.assertContains(response, 'Выбранное оборудование уже забронировано')
        self.assertTrue(response.context['form'].non_field_errors())
        self.assertEqual(list(Reservation.objects.values_list('purpose', flat=True)), ['Сохранено'])
