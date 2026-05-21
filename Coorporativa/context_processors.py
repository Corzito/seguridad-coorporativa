from django.utils import timezone


def mantenimientos_proximos(request):
    """Inyecta los mantenimientos proximos en todas las plantillas (solo para admin)."""
    if not request.user.is_authenticated:
        return {}
    try:
        if not request.user.perfil.es_admin:
            return {}
    except Exception:
        return {}

    from Coorporativa.models import Mantenimiento
    todos = Mantenimiento.objects.filter(estado='PROGRAMADO').select_related(
        'camara', 'planta__ubicacion', 'ubicacion'
    )
    proximos = [m for m in todos if m.esta_proximo or m.esta_vencido]
    proximos.sort(key=lambda m: m.fecha_mantenimiento)

    return {
        'mant_proximos': proximos,
        'mant_proximos_count': len(proximos),
    }