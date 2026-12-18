from django.utils import timezone
def mantenimientos_proximos(request):
    """Inyecta mantenimientos proximos (admin y operador) y avisos de segundo fallo (solo admin)."""
    if not request.user.is_authenticated:
        return {}
    try:
        perfil = request.user.perfil
        es_admin = perfil.es_admin
        es_operador = perfil.es_operador
        if not (es_admin or es_operador):
            return {}
    except Exception:
        return {}
    from Coorporativa.models import Mantenimiento, Novedad
    todos = Mantenimiento.objects.filter(estado='PROGRAMADO').select_related(
        'camara', 'planta__ubicacion', 'ubicacion'
    )
    proximos = [m for m in todos if m.esta_proximo or m.esta_vencido]
    proximos.sort(key=lambda m: m.fecha_mantenimiento)

    # Avisos de segundo fallo que el admin aun no ha visto (solo admin)
    avisos_segundo_fallo = []
    if es_admin:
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