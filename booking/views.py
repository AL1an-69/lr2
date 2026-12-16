from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import ReservationFilter, ReservationForm
from .models import Equipment, Reservation


@login_required
@require_safe
def catalog(request):
    now = timezone.now()
    current = Reservation.objects.filter(
        equipment_id=OuterRef('pk'), confirmed=True, start__lte=now, end__gt=now,
    )
    equipment = Equipment.objects.annotate(occupied=Exists(current))
    return render(request, 'booking/catalog.html', {'equipment': equipment})


@login_required
@require_safe
def reservation_list(request):
    items = Reservation.objects.filter(user=request.user).select_related('equipment').order_by('-start')
    filters = ReservationFilter(request.GET)
    if filters.is_valid():
        if filters.cleaned_data['equipment']:
            items = items.filter(equipment=filters.cleaned_data['equipment'])
        if filters.cleaned_data['date']:
            items = items.filter(start__date=filters.cleaned_data['date'])
    return render(request, 'booking/list.html', {'items': items, 'filters': filters})


@login_required
@require_http_methods(['GET', 'POST'])
def reservation_form(request, pk=None):
    if pk is None:
        item = Reservation(user=request.user)
    else:
        item = get_object_or_404(Reservation, pk=pk, user=request.user, cancelled_at__isnull=True)
    form = ReservationForm(request.POST if request.method == 'POST' else None, instance=item)
    if request.method == 'POST' and form.is_valid():
        if pk is None:
            form.save()
        else:
            changed = Reservation.objects.filter(
                pk=pk, user=request.user, cancelled_at__isnull=True,
            ).update(**{field: form.cleaned_data[field] for field in ReservationForm.Meta.fields})
            if not changed:
                messages.error(request, 'Бронирование уже отменено или удалено.')
                return redirect('booking:list')
        messages.success(request, 'Бронирование сохранено.')
        return redirect('booking:list')
    return render(request, 'booking/form.html', {'form': form, 'editing': pk is not None})


@login_required
@require_POST
def reservation_cancel(request, pk):
    item = get_object_or_404(Reservation, pk=pk, user=request.user)
    changed = Reservation.objects.filter(pk=item.pk, user=request.user, cancelled_at__isnull=True).update(
        confirmed=False, cancelled_at=timezone.now(),
    )
    if changed:
        messages.success(request, 'Бронирование отменено. Запись сохранена в истории.')
    return redirect('booking:list')


@login_required
@require_POST
def reservation_delete(request, pk):
    item = get_object_or_404(Reservation, pk=pk, user=request.user, cancelled_at__isnull=True)
    item.delete()
    messages.success(request, 'Бронирование удалено.')
    return redirect('booking:list')
