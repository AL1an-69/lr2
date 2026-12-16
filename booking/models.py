from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Equipment(models.Model):
    name = models.CharField('Название', max_length=120)
    inventory_number = models.CharField('Инвентарный номер', max_length=30, unique=True)
    is_active = models.BooleanField('Активно', default=True)

    class Meta:
        ordering = ['name', 'pk']
        verbose_name = 'оборудование'
        verbose_name_plural = 'оборудование'

    def __str__(self):
        return f'{self.name} ({self.inventory_number})'


class Reservation(models.Model):
    equipment = models.ForeignKey(
        Equipment, on_delete=models.PROTECT, related_name='reservations',
        verbose_name='Оборудование',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name='Владелец',
    )
    start = models.DateTimeField('Начало')
    end = models.DateTimeField('Окончание')
    confirmed = models.BooleanField('Подтверждено', default=True)
    purpose = models.CharField('Цель', max_length=200)
    cancelled_at = models.DateTimeField('Дата отмены', null=True, blank=True, editable=False)

    class Meta:
        verbose_name = 'бронирование'
        verbose_name_plural = 'бронирования'
        indexes = [models.Index(fields=['equipment', 'confirmed', 'start'])]
        constraints = [
            models.CheckConstraint(condition=Q(start__lt=F('end')), name='booking_start_before_end'),
            models.CheckConstraint(
                condition=Q(cancelled_at__isnull=True) | Q(confirmed=False),
                name='booking_cancelled_not_confirmed',
            ),
        ]

    def clean(self):
        super().clean()
        if self.start and self.end and self.start >= self.end:
            raise ValidationError({'end': 'Окончание должно быть позже начала.'})
        if self.cancelled_at and self.confirmed:
            raise ValidationError({'confirmed': 'Отменённую бронь нельзя подтвердить.'})
        equipment = Equipment.objects.filter(pk=self.equipment_id).first()
        if not self.confirmed or equipment is None:
            return
        if not equipment.is_active:
            raise ValidationError({'equipment': 'Это оборудование сейчас недоступно.'})
        if self.start and self.end:
            conflicts = Reservation.objects.filter(
                equipment=equipment, confirmed=True, start__lt=self.end, end__gt=self.start,
            ).exclude(pk=self.pk)
            if conflicts.exists():
                raise ValidationError(
                    'Выбранное оборудование уже забронировано на указанный период. Выберите другое время.'
                )

    @property
    def status(self):
        if self.cancelled_at:
            return 'Отменено'
        return 'Подтверждено' if self.confirmed else 'Не подтверждено'

    def __str__(self):
        return f'{self.equipment} / {self.start:%d.%m.%Y %H:%M}'
