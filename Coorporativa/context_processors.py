from django.utils import timezone
def mantenimientos_proximos(request):
    """Inyecta los mantenimientos proximos y novedades pendientes en todas las plantillas (solo admin)."""
    if not request.user.is_authenticated:
        return {}
    try:
        if not request.user.perfil.es_admin:
            return {}
    except Exception:
        return {}
    from Coorporativa.models import Mantenimiento, Novedad
    todos = Mantenimiento.objects.filter(estado='PROGRAMADO').select_related(
        'camara', 'planta__ubicacion', 'ubicacion'
    )
    proximos = [m for m in todos if m.esta_proximo or m.esta_vencido]
    proximos.sort(key=lambda m: m.fecha_mantenimiento)

    # Novedades pendientes de aprobacion (creadas por operadores)
    novedades_pendientes = list(
        Novedad.objects.filter(estado_aprobacion='PENDIENTE')
        .select_related('planta__ubicacion')
        .order_by('-fecha_creacion')[:10]
    )

    return {
        'mant_proximos': proximos,
        'mant_proximos_count': len(proximos),
        'novedades_pendientes': novedades_pendientes,
        'novedades_pendientes_count': len(novedades_pendientes),
    }