from django import forms
from django.utils import timezone
from .models import Novedad, Ubicacion, Planta, Camara


SUBCATEGORIAS_POR_CATEGORIA = {
    'ENERGIA': [
        ('ENERGIA_APAGON', 'Apagon / Corte de energia'),
        ('ENERGIA_EBSA_ENEL', 'Falla por mantenimiento de empresa de energia (EBSA/ENEL)'),
        ('ENERGIA_COMPANIA', 'Falla por mantenimiento de personal de la compania'),
        ('ENERGIA_CLIMA', 'Factor climatico'),
        ('ENERGIA_DESCONOCIDO', 'Factor desconocido'),
    ],
    'INTERNET': [
        ('INTERNET_CONTRATISTA', 'Falla por mantenimiento o novedad con el contratista'),
        ('INTERNET_TERCEROS', 'Falla por danos ocasionados por terceros'),
        ('INTERNET_CLIMA', 'Equipos que presentan dano por factor climatico'),
        ('INTERNET_DESCONOCIDO', 'Factor desconocido'),
    ],
    'SISTEMAS': [
        ('SISTEMAS_MTTO_HW', 'Mantenimiento preventivo/correctivo de hardware - firmware'),
        ('SISTEMAS_SOBRETENSION', 'Bloqueo de equipos por sobre tension'),
        ('SISTEMAS_TERCEROS', 'Falla por danos ocasionados por terceros'),
        ('SISTEMAS_TIEMPO_USO', 'Equipos que presentan dano por tiempo de uso o requieren mantenimiento'),
    ],
}


class NovedadForm(forms.ModelForm):
    """Formulario para crear/editar una novedad. Las camaras se guardan manualmente en la vista."""

    ubicacion = forms.ModelChoiceField(
        queryset=Ubicacion.objects.filter(activo=True).order_by('nombre'),
        label="Ubicacion",
        empty_label="Selecciona una ubicacion...",
        widget=forms.Select(attrs={'class': 'form-select form-select-lg', 'id': 'id_ubicacion'})
    )

    class Meta:
        model = Novedad
        # Notar: NO incluimos 'camaras' aqui (se maneja manualmente en la vista)
        fields = [
            'planta',
            'categoria',
            'subcategoria',
            'fecha',
            'hora_falla',
            'hora_restablecimiento',
            'observaciones',
            'reportado_por',
        ]
        widgets = {
            'planta': forms.Select(attrs={
                'class': 'form-select form-select-lg',
                'id': 'id_planta',
            }),
            'categoria': forms.HiddenInput(attrs={'id': 'id_categoria'}),
            'subcategoria': forms.Select(attrs={
                'class': 'form-select form-select-lg',
                'id': 'id_subcategoria'
            }),
            'fecha': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control form-control-lg',
            }),
            'hora_falla': forms.TimeInput(attrs={
                'type': 'time',
                'class': 'form-control form-control-lg',
                'disabled': 'disabled',
            }),
            'hora_restablecimiento': forms.TimeInput(attrs={
                'type': 'time',
                'class': 'form-control form-control-lg',
            }),
            'observaciones': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Detalles adicionales (opcional)...',
            }),
            'reportado_por': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Tu nombre o codigo',
            }),
        }
        labels = {
            'planta': 'Planta / Mina / Maquila',
            'subcategoria': 'Subcategoria',
            'fecha': 'Dia',
            'hora_falla': 'Hora falla',
            'hora_restablecimiento': 'Hora restablecimiento',
            'observaciones': 'Observaciones',
            'reportado_por': 'Reportado por',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['hora_falla'].disabled = True
        self.fields['hora_falla'].required = False
        self.fields['fecha'].widget.attrs['min'] = timezone.localdate().isoformat()

        # Por defecto, las plantas vienen vacias (cascada con JS)
        self.fields['planta'].queryset = Planta.objects.none()
        self.fields['planta'].empty_label = "Primero selecciona una ubicacion"

        # Si estamos editando una novedad existente, pre-llenar selects
        if self.instance and self.instance.pk and self.instance.planta:
            ubi = self.instance.planta.ubicacion
            self.fields['ubicacion'].initial = ubi
            self.fields['planta'].queryset = Planta.objects.filter(ubicacion=ubi, activo=True).order_by('nombre')

    def clean_fecha(self):
        fecha = self.cleaned_data.get('fecha')
        if fecha and fecha < timezone.localdate():
            raise forms.ValidationError("No puedes seleccionar una fecha anterior al día actual.")
        return fecha

        # Si llega POST con ubicacion, validar correctamente
        if 'ubicacion' in self.data:
            try:
                ubicacion_id = int(self.data.get('ubicacion'))
                self.fields['planta'].queryset = Planta.objects.filter(ubicacion_id=ubicacion_id, activo=True).order_by('nombre')
            except (ValueError, TypeError):
                pass

    def clean(self):
        cleaned = super().clean()
        categoria = cleaned.get('categoria')
        subcategoria = cleaned.get('subcategoria')

        if categoria and subcategoria:
            subs_validas = [s[0] for s in SUBCATEGORIAS_POR_CATEGORIA.get(categoria, [])]
            if subcategoria not in subs_validas:
                raise forms.ValidationError(
                    "La subcategoria seleccionada no corresponde a la categoria elegida."
                )

        return cleaned