from django.utils import timezone
def mantenimientos_proximos(request):
    """Inyecta mantenimientos proximos y avisos de segundo fallo en todas las plantillas (solo admin)."""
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

    # Avisos de segundo fallo que el admin aun no ha visto
    avisos_segundo_fallo = list(
        Novedad.objects.filter(es_segundo_fallo=True, aviso_visto=False)
        .select_related('planta__ubicacion')
        .order_by('-fecha_creacion')[:10]
    )

    return {
        'mant_proximos': proximos,
        'mant_proximos_count': len(proximos),
        'novedades_pendientes': avisos_segundo_fallo,
        'novedades_pendientes_count': len(avisos_segundo_fallo),
    }