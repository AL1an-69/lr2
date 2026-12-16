from django import forms

from .models import Equipment, Reservation


class ReservationForm(forms.ModelForm):
    class Meta:
        model = Reservation
        fields = ('equipment', 'start', 'end', 'purpose')
        widgets = {
            field: forms.DateTimeInput(format='%Y-%m-%dT%H:%M', attrs={'type': 'datetime-local'})
            for field in ('start', 'end')
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['equipment'].queryset = Equipment.objects.filter(is_active=True)


class ReservationFilter(forms.Form):
    equipment = forms.ModelChoiceField(
        label='Оборудование', queryset=Equipment.objects.all(), required=False,
        empty_label='Все устройства',
    )
    date = forms.DateField(
        label='Дата начала', required=False, input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date'}),
    )
