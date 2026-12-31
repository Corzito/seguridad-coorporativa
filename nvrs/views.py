import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .isapi import fetch_channel_snapshot
from .models import NVRAlert, NVRDevice
from .services import get_background_sync_status, start_background_sync_all, sync_nvr


def _is_admin(user):
    if not user or not user.is_authenticated:
        return False
    perfil = getattr(user, 'perfil', None)
    return bool(user.is_superuser or user.is_staff or getattr(perfil, 'es_admin', False))


def _can_sync(user):
    if not user or not user.is_authenticated:
        return False
    perfil = getattr(user, 'perfil', None)
    if perfil and getattr(perfil, 'solo_lectura', False):
        return False
    return True


def _format_uptime(seconds):
    if seconds is None:
        return '—'
    days, rem = divmod(int(seconds), 86400)
    hrs, rem = divmod(rem, 3600)
    mins, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hrs:02d}h {mins:02d}m"
    return f"{hrs:02d}h {mins:02d}m"


_MESES_ES = ('Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic')


def _format_local(dt):
    if not dt:
        return ''
    local_dt = timezone.localtime(dt)
    mes = _MESES_ES[local_dt.month - 1]
    return f"{local_dt.day:02d} {mes} {local_dt.year} · {local_dt.strftime('%I:%M %p')}"


def _format_date_es(dt):
    if not dt:
        return '—'
    local_dt = timezone.localtime(dt)
    mes = _MESES_ES[local_dt.month - 1]
    return f"{local_dt.day:02d} {mes} {local_dt.year}"


def _format_iso_es(raw):
    if not raw:
        return ''
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
        mes = _MESES_ES[dt.month - 1]
        return f"{dt.day:02d} {mes} {dt.year} · {dt.strftime('%I:%M %p')}"
    except Exception:
        return str(raw)


def _serialize_nvr(nvr, include_details=False):
    hdd_tb = round((nvr.hdd_capacidad_gb or 0.0) / 1024.0, 2)
    ram_pct = None
    if nvr.ram_usada_mb is not None and nvr.ram_total_mb:
        ram_pct = round(min(100, max(0, (nvr.ram_usada_mb / nvr.ram_total_mb) * 100)), 1)

    data = {
        'id': nvr.id,
        'nombre': nvr.nombre,
        'ubicacion': nvr.ubicacion,
        'protocolo': nvr.protocolo,
        'host': nvr.host,
        'port': nvr.port,
        'username': nvr.username,
        'has_password': bool(nvr.password),
        'url': nvr.base_url,
        'activo': nvr.activo,
        'estado': nvr.estado,
        'ultimo_error': nvr.ultimo_error,
        'modelo': nvr.modelo,
        'serial': nvr.serial,
        'firmware': nvr.firmware,
        'mac': nvr.mac,
        'uptime_text': _format_uptime(nvr.uptime_segundos),
        'ram_usada_mb': round(nvr.ram_usada_mb, 0) if nvr.ram_usada_mb is not None else None,
        'ram_total_mb': round(nvr.ram_total_mb, 0) if nvr.ram_total_mb is not None else None,
        'ram_pct': ram_pct,
        'hora_nvr': _format_iso_es(nvr.hora_nvr),
        'modo_hora': nvr.modo_hora,
        'hdd_ok': nvr.hdd_ok,
        'hdd_total': nvr.hdd_total,
        'hdd_capacidad_gb': nvr.hdd_capacidad_gb,
        'hdd_capacidad_tb': hdd_tb,
        'camaras_total': nvr.camaras_total,
        'camaras_online': nvr.camaras_online,
        'camaras_offline': nvr.camaras_offline,
        'min_dias_retencion': nvr.min_dias_retencion,
        'ultima_sync': _format_local(nvr.ultima_sync),
    }

    if include_details:
        data['canales'] = [
            {
                'id': c.channel_id,
                'track_id': c.track_id,
                'nombre': c.nombre,
                'ip': c.ip,
                'online': c.online,
                'primera_grabacion': _format_date_es(c.primera_grabacion),
                'dias_retencion': c.dias_retencion,
            }
            for c in nvr.canales.all().order_by('channel_id')
        ]
        data['discos'] = [
            {
                'id': d.hdd_id,
                'nombre': d.nombre,
                'estado': d.estado,
                'capacidad_gb': d.capacidad_gb,
                'capacidad_tb': round((d.capacidad_gb or 0.0) / 1024.0, 2),
                'libre_gb': d.libre_gb,
            }
            for d in nvr.discos.all().order_by('hdd_id')
        ]
    return data


def _compute_kpis(nvrs):
    total_nvrs = len(nvrs)
    online_nvrs = sum(1 for n in nvrs if n.estado == 'online')
    cam_total = sum(n.camaras_total for n in nvrs)
    cam_online = sum(n.camaras_online for n in nvrs)
    cam_offline = sum(n.camaras_offline for n in nvrs)
    hdd_ok = sum(n.hdd_ok for n in nvrs)
    hdd_total = sum(n.hdd_total for n in nvrs)
    rets = [n.min_dias_retencion for n in nvrs if n.min_dias_retencion is not None]
    return {
        'total_nvrs': total_nvrs,
        'online_nvrs': online_nvrs,
        'cam_total': cam_total,
        'cam_online': cam_online,
        'cam_offline': cam_offline,
        'hdd_ok': hdd_ok,
        'hdd_total': hdd_total,
        'min_retencion': min(rets) if rets else None,
    }


def _parse_body(request):
    if request.content_type and 'application/json' in request.content_type:
        return json.loads(request.body or '{}')
    return request.POST


@login_required
def index(request):
    nvrs = list(NVRDevice.objects.all().order_by('nombre', 'id'))
    return render(request, 'nvrs/index.html', {
        'is_nvrs_module': True,
        'nvrs_data': [_serialize_nvr(n) for n in nvrs],
        'kpis': _compute_kpis(nvrs),
        'can_admin': _is_admin(request.user),
        'can_sync': _can_sync(request.user),
    })


@login_required
def api_nvrs(request, nvr_id=None):
    if request.method == 'GET':
        if nvr_id is not None:
            nvr = NVRDevice.objects.prefetch_related('canales', 'discos').filter(id=nvr_id).first()
            if not nvr:
                return JsonResponse({'ok': False, 'error': 'NVR no encontrado.'}, status=404)
            return JsonResponse({'ok': True, 'nvr': _serialize_nvr(nvr, include_details=True)})

        nvrs = list(NVRDevice.objects.all().order_by('nombre', 'id'))
        return JsonResponse({
            'ok': True,
            'nvrs': [_serialize_nvr(n) for n in nvrs],
            'kpis': _compute_kpis(nvrs),
        })

    if not _is_admin(request.user):
        return JsonResponse({'ok': False, 'error': 'Solo administradores pueden gestionar NVRs.'}, status=403)

    if request.method == 'POST':
        try:
            body = _parse_body(request)
            nombre = str(body.get('nombre', '') or '').strip()
            host = str(body.get('host', '') or '').strip()
            port = int(body.get('port') or 80)
            protocolo = str(body.get('protocolo', 'http') or 'http').strip().lower()
            if protocolo not in ('http', 'https'):
                protocolo = 'http'
            if not nombre or not host:
                return JsonResponse({'ok': False, 'error': 'Nombre e IP/host son obligatorios.'}, status=400)
            if port <= 0 or port > 65535:
                return JsonResponse({'ok': False, 'error': 'El puerto debe estar entre 1 y 65535.'}, status=400)

            nvr = NVRDevice(
                nombre=nombre[:150],
                ubicacion=str(body.get('ubicacion', '') or '').strip()[:150],
                protocolo=protocolo,
                host=host[:120],
                port=port,
                username=str(body.get('username', 'admin') or 'admin').strip()[:100],
                password=str(body.get('password', '') or ''),
                activo=True,
            )
            nvr.save()
            if nvr.password:
                sync_nvr(nvr, include_retention=True)
            nvr.refresh_from_db()
            return JsonResponse({
                'ok': True,
                'message': f"NVR '{nvr.nombre}' registrado.",
                'nvr': _serialize_nvr(nvr, include_details=True),
            }, status=201)
        except (ValueError, TypeError) as exc:
            return JsonResponse({'ok': False, 'error': f'Datos inválidos: {exc}'}, status=400)

    if nvr_id is None:
        return JsonResponse({'ok': False, 'error': 'Se requiere el ID del NVR.'}, status=400)

    nvr = NVRDevice.objects.filter(id=nvr_id).first()
    if not nvr:
        return JsonResponse({'ok': False, 'error': 'NVR no encontrado.'}, status=404)

    if request.method in ('PUT', 'PATCH'):
        try:
            body = _parse_body(request)
            if 'nombre' in body:
                nombre = str(body.get('nombre', '') or '').strip()
                if not nombre:
                    return JsonResponse({'ok': False, 'error': 'El nombre no puede estar vacío.'}, status=400)
                nvr.nombre = nombre[:150]
            if 'ubicacion' in body:
                nvr.ubicacion = str(body.get('ubicacion', '') or '').strip()[:150]
            if 'protocolo' in body and str(body['protocolo']).lower() in ('http', 'https'):
                nvr.protocolo = str(body['protocolo']).lower()
            if 'host' in body:
                host = str(body.get('host', '') or '').strip()
                if not host:
                    return JsonResponse({'ok': False, 'error': 'La IP/host no puede estar vacía.'}, status=400)
                nvr.host = host[:120]
            if 'port' in body:
                port = int(body['port'] or 80)
                if port <= 0 or port > 65535:
                    return JsonResponse({'ok': False, 'error': 'El puerto debe estar entre 1 y 65535.'}, status=400)
                nvr.port = port
            if 'username' in body:
                nvr.username = str(body.get('username', 'admin') or 'admin').strip()[:100]
            if body.get('password'):
                nvr.password = str(body['password'])
            if 'activo' in body:
                nvr.activo = bool(body['activo'])
            nvr.save()
            return JsonResponse({
                'ok': True,
                'message': f"NVR '{nvr.nombre}' actualizado.",
                'nvr': _serialize_nvr(nvr),
            })
        except (ValueError, TypeError) as exc:
            return JsonResponse({'ok': False, 'error': f'Datos inválidos: {exc}'}, status=400)

    if request.method == 'DELETE':
        label = nvr.nombre
        nvr.delete()
        return JsonResponse({'ok': True, 'message': f"NVR '{label}' eliminado."})

    return JsonResponse({'ok': False, 'error': f'Método {request.method} no permitido.'}, status=405)


@login_required
@require_POST
def api_sync_nvr(request, nvr_id):
    if not _can_sync(request.user):
        return JsonResponse({'ok': False, 'error': 'No tienes permiso para sincronizar NVRs.'}, status=403)

    nvr = get_object_or_404(NVRDevice, id=nvr_id)
    res = sync_nvr(nvr, include_retention=True)
    nvr.refresh_from_db()
    nvrs = list(NVRDevice.objects.all().order_by('nombre', 'id'))
    return JsonResponse({
        'ok': res.get('ok', False),
        'error': res.get('error', ''),
        'message': f"'{nvr.nombre}' sincronizado ({nvr.camaras_online}/{nvr.camaras_total} online)." if res.get('ok') else res.get('error', 'Error sincronizando NVR.'),
        'nvr': _serialize_nvr(nvr, include_details=True),
        'kpis': _compute_kpis(nvrs),
    }, status=200 if res.get('ok') else 502)


@login_required
@require_POST
def api_sync_all(request):
    if not _can_sync(request.user):
        return JsonResponse({'ok': False, 'error': 'No tienes permiso para sincronizar NVRs.'}, status=403)

    started, state = start_background_sync_all(max_workers=6, include_retention=True)
    total = state.get('total', 0)
    if total == 0:
        msg = 'No hay NVRs activos para sincronizar.'
    elif started:
        msg = f"Sincronización iniciada en segundo plano ({total} NVR{'s' if total != 1 else ''})."
    else:
        msg = f"Ya hay una sincronización en curso ({state.get('done', 0)}/{total})."

    return JsonResponse({
        'ok': True,
        'started': started,
        'sync': state,
        'message': msg,
    }, status=202 if (started and total > 0) else 200)


@login_required
def api_sync_all_status(request):
    if request.method != 'GET':
        return JsonResponse({'ok': False, 'error': f'Método {request.method} no permitido.'}, status=405)

    state = get_background_sync_status()
    all_nvrs = list(NVRDevice.objects.all().order_by('nombre', 'id'))
    return JsonResponse({
        'ok': True,
        'sync': state,
        'nvrs': [_serialize_nvr(n) for n in all_nvrs],
        'kpis': _compute_kpis(all_nvrs),
    })


@login_required
def api_channel_snapshot(request, nvr_id, channel_id):
    nvr = get_object_or_404(NVRDevice, id=nvr_id)
    img_bytes, content_type, err = fetch_channel_snapshot(nvr, channel_id)
    if err or not img_bytes:
        return JsonResponse({'ok': False, 'error': err or 'Sin imagen'}, status=502)
    resp = HttpResponse(img_bytes, content_type=content_type or 'image/jpeg')
    resp['Cache-Control'] = 'no-store'
    return resp


@login_required
@require_POST
def api_mark_alerts_seen(request):
    if not _can_sync(request.user):
        return JsonResponse({'ok': False, 'error': 'No tienes permiso para gestionar alertas.'}, status=403)
    try:
        body = _parse_body(request)
    except Exception:
        body = {}

    alert_types = ('offline', 'nvr_offline', 'hdd_error')
    alert_id = body.get('alert_id')
    if alert_id:
        try:
            updated = NVRAlert.objects.filter(id=int(alert_id), visto=False).update(visto=True)
        except (TypeError, ValueError):
            return JsonResponse({'ok': False, 'error': 'ID de alerta inválido.'}, status=400)
    else:
        updated = NVRAlert.objects.filter(event_type__in=alert_types, visto=False).update(visto=True)

    remaining = NVRAlert.objects.filter(event_type__in=alert_types, visto=False).count()
    return JsonResponse({'ok': True, 'updated': updated, 'remaining': remaining})
