def nvr_alertas(request):
    if not request.user.is_authenticated:
        return {}
    try:
        perfil = request.user.perfil
        if not (perfil.es_admin or perfil.es_operador):
            return {}
    except Exception:
        return {}

    from nvrs.models import NVRAlert

    qs = NVRAlert.objects.filter(
        event_type__in=('offline', 'nvr_offline', 'hdd_error'),
        visto=False,
    ).select_related('nvr')
    return {
        'nvr_alertas_pendientes': list(qs[:30]),
        'nvr_alertas_count': qs.count(),
    }
