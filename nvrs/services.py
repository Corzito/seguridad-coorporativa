import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

from .isapi import fetch_nvr_snapshot
from .models import NVRDevice, NVRChannel, NVRDisk, NVRAlert

_bg_sync_lock = threading.Lock()
_bg_sync_state = {
    'running': False,
    'total': 0,
    'done': 0,
    'ok_count': 0,
    'failed': 0,
    'started_at': None,
    'finished_at': None,
    'error': '',
}


def _is_hdd_error(estado_lower):
    return bool(estado_lower) and estado_lower not in ('ok', 'normal', 'active', 'notexist', 'sleeping', 'idle')


def sync_nvr(nvr: NVRDevice, include_retention: bool = True) -> dict:
    now = timezone.now()
    prev_nvr_estado = nvr.estado
    result = fetch_nvr_snapshot(nvr, include_retention=include_retention)

    if not result.get('ok'):
        nvr.estado = result.get('status', 'offline')
        nvr.ultimo_error = (result.get('error') or 'Error desconocido')[:255]
        nvr.ultima_sync = now
        nvr.save(update_fields=['estado', 'ultimo_error', 'ultima_sync'])
        if prev_nvr_estado == 'online':
            NVRAlert.objects.create(
                nvr=nvr,
                event_type='nvr_offline',
                channel_name=nvr.nombre[:200],
                detail=nvr.ultimo_error,
            )
        return {'ok': False, 'error': nvr.ultimo_error, 'estado': nvr.estado}

    dev = result.get('device') or {}
    discos = result.get('discos') or []
    canales = result.get('canales') or []

    with transaction.atomic():
        prev_hdds = {
            d.hdd_id: (d.estado or '').lower()
            for d in nvr.discos.all().only('hdd_id', 'estado')
        }
        has_previous_hdds = bool(prev_hdds)

        seen_hdd_ids = []
        hdd_total = 0
        hdd_ok = 0
        hdd_cap_gb = 0.0
        new_hdd_alerts = []
        recovered_hdd_ids = []
        for d in discos:
            hid = d['hdd_id']
            seen_hdd_ids.append(hid)
            hdd_name = (d.get('nombre') or f'HDD {hid}')[:200]
            hdd_estado = d.get('estado', 'unknown')
            st_lower = (hdd_estado or '').lower()

            if has_previous_hdds and hid in prev_hdds:
                was_err = _is_hdd_error(prev_hdds[hid])
                now_err = _is_hdd_error(st_lower)
                if not was_err and now_err:
                    new_hdd_alerts.append(
                        NVRAlert(
                            nvr=nvr,
                            hdd_id=hid,
                            channel_name=hdd_name,
                            detail=f"Estado: {hdd_estado}"[:255],
                            event_type='hdd_error',
                        )
                    )
                elif was_err and not now_err:
                    recovered_hdd_ids.append(hid)

            NVRDisk.objects.update_or_create(
                nvr=nvr,
                hdd_id=hid,
                defaults={
                    'nombre': hdd_name[:100],
                    'estado': hdd_estado,
                    'capacidad_gb': d.get('capacidad_gb', 0.0),
                    'libre_gb': d.get('libre_gb', 0.0),
                },
            )
            if st_lower != 'notexist':
                hdd_total += 1
                hdd_cap_gb += float(d.get('capacidad_gb', 0.0) or 0.0)
                if st_lower in ('ok', 'normal', 'active'):
                    hdd_ok += 1
        nvr.discos.exclude(hdd_id__in=seen_hdd_ids).delete()
        if new_hdd_alerts:
            NVRAlert.objects.bulk_create(new_hdd_alerts)
        if recovered_hdd_ids:
            NVRAlert.objects.filter(
                nvr=nvr,
                hdd_id__in=recovered_hdd_ids,
                event_type='hdd_error',
                visto=False,
            ).update(visto=True)

        NVRAlert.objects.filter(
            nvr=nvr,
            event_type='nvr_offline',
            visto=False,
        ).update(visto=True)

        prev_channels = {
            c.channel_id: c.online
            for c in nvr.canales.all().only('channel_id', 'online')
        }
        has_previous_sync = bool(prev_channels)

        seen_ch_ids = []
        cam_online = 0
        retention_values = []
        new_offline_alerts = []
        recovered_channel_ids = []
        for ch in canales:
            cid = ch['channel_id']
            seen_ch_ids.append(cid)
            is_online = bool(ch.get('online'))
            if is_online:
                cam_online += 1

            ch_name = ch.get('nombre', f'Canal {cid}')[:200]
            ch_ip = (ch.get('ip') or '')[:64]

            if has_previous_sync and cid in prev_channels:
                if prev_channels[cid] and not is_online:
                    new_offline_alerts.append(
                        NVRAlert(
                            nvr=nvr,
                            channel_id=cid,
                            channel_name=ch_name,
                            channel_ip=ch_ip,
                            event_type='offline',
                        )
                    )
                elif not prev_channels[cid] and is_online:
                    recovered_channel_ids.append(cid)

            defaults = {
                'nombre': ch_name,
                'ip': ch_ip,
                'online': is_online,
                'track_id': (ch.get('track_id') or '')[:20],
                'ultima_sync': now,
            }
            if include_retention:
                defaults['primera_grabacion'] = ch.get('primera_grabacion')
                defaults['dias_retencion'] = ch.get('dias_retencion')

            obj, _ = NVRChannel.objects.update_or_create(
                nvr=nvr,
                channel_id=cid,
                defaults=defaults,
            )
            if obj.dias_retencion is not None:
                retention_values.append(obj.dias_retencion)
        nvr.canales.exclude(channel_id__in=seen_ch_ids).delete()
        if new_offline_alerts:
            NVRAlert.objects.bulk_create(new_offline_alerts)
        if recovered_channel_ids:
            NVRAlert.objects.filter(
                nvr=nvr,
                channel_id__in=recovered_channel_ids,
                event_type='offline',
                visto=False,
            ).update(visto=True)

        nvr.estado = 'online'
        nvr.ultimo_error = ''
        nvr.modelo = (dev.get('modelo') or '')[:100]
        nvr.serial = (dev.get('serial') or '')[:150]
        nvr.firmware = (dev.get('firmware') or '')[:100]
        nvr.mac = (dev.get('mac') or '')[:40]
        nvr.uptime_segundos = result.get('uptime_segundos')
        nvr.ram_usada_mb = result.get('ram_usada_mb')
        nvr.ram_total_mb = result.get('ram_total_mb')
        nvr.hora_nvr = (result.get('hora_nvr') or '')[:60]
        nvr.modo_hora = (result.get('modo_hora') or '')[:30]

        nvr.hdd_ok = hdd_ok
        nvr.hdd_total = hdd_total
        nvr.hdd_capacidad_gb = round(hdd_cap_gb, 1)

        nvr.camaras_total = len(canales)
        nvr.camaras_online = cam_online
        nvr.camaras_offline = max(0, len(canales) - cam_online)
        nvr.min_dias_retencion = min(retention_values) if retention_values else None
        nvr.ultima_sync = now
        if include_retention:
            nvr.ultima_sync_retencion = now
        nvr.save()

    return {'ok': True, 'estado': 'online'}


def sync_nvrs_batch(
    fast_workers=6,
    retention_workers=3,
    retention_batch=15,
    retention_interval_hours=12,
    force_retention=False,
    stop_event=None,
    log_fn=None,
):
    now = timezone.now()
    cutoff = now - timedelta(hours=retention_interval_hours)
    qs = NVRDevice.objects.filter(activo=True).order_by(
        F('ultima_sync_retencion').asc(nulls_first=True), 'id'
    )
    all_nvrs = list(qs)
    if not all_nvrs:
        return {'total': 0, 'ok': 0, 'failed': 0, 'retention_checked': 0}

    if force_retention:
        retention_nvrs = all_nvrs
        fast_nvrs = []
    else:
        due = [
            n for n in all_nvrs
            if n.ultima_sync_retencion is None or n.ultima_sync_retencion <= cutoff
        ]
        retention_nvrs = due[:max(0, int(retention_batch))]
        retention_ids = {n.id for n in retention_nvrs}
        fast_nvrs = [n for n in all_nvrs if n.id not in retention_ids]

    stats = {'total': len(all_nvrs), 'ok': 0, 'failed': 0, 'retention_checked': 0}

    def _run_one(dev, include_ret):
        if stop_event and stop_event.is_set():
            return None
        prev_state = dev.estado
        try:
            res = sync_nvr(dev, include_retention=include_ret)
            if log_fn and prev_state != res.get('estado'):
                mode = 'retención' if include_ret else 'rápida'
                err = f" ({res.get('error')})" if not res.get('ok') else ''
                log_fn(f"[NVR] {dev.nombre} ({dev.host}:{dev.port}) [{mode}]: {prev_state} -> {res.get('estado')}{err}")
            return res
        except Exception as exc:
            if log_fn:
                log_fn(f"[NVR] Error sincronizando {dev.nombre}: {exc}")
            return {'ok': False, 'estado': 'error'}
        finally:
            connection.close()

    if fast_nvrs and not (stop_event and stop_event.is_set()):
        workers = max(1, min(int(fast_workers), len(fast_nvrs)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for res in pool.map(lambda d: _run_one(d, False), fast_nvrs):
                if res is None:
                    continue
                if res.get('ok'):
                    stats['ok'] += 1
                else:
                    stats['failed'] += 1

    if retention_nvrs and not (stop_event and stop_event.is_set()):
        workers = max(1, min(int(retention_workers), len(retention_nvrs)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for res in pool.map(lambda d: _run_one(d, True), retention_nvrs):
                if res is None:
                    continue
                stats['retention_checked'] += 1
                if res.get('ok'):
                    stats['ok'] += 1
                else:
                    stats['failed'] += 1

    return stats


def get_background_sync_status():
    with _bg_sync_lock:
        return dict(_bg_sync_state)


def start_background_sync_all(max_workers=6, include_retention=True):
    with _bg_sync_lock:
        if _bg_sync_state['running']:
            return False, dict(_bg_sync_state)

        nvrs = list(NVRDevice.objects.filter(activo=True).order_by('nombre', 'id'))
        now_iso = timezone.localtime(timezone.now()).isoformat()
        _bg_sync_state.update({
            'running': bool(nvrs),
            'total': len(nvrs),
            'done': 0,
            'ok_count': 0,
            'failed': 0,
            'started_at': now_iso,
            'finished_at': None if nvrs else now_iso,
            'error': '',
        })
        if not nvrs:
            return True, dict(_bg_sync_state)
        snapshot = dict(_bg_sync_state)

    def _run_job():
        try:
            def _one(dev):
                ok = False
                try:
                    res = sync_nvr(dev, include_retention=include_retention)
                    ok = bool(res.get('ok'))
                except Exception:
                    ok = False
                finally:
                    connection.close()
                    with _bg_sync_lock:
                        _bg_sync_state['done'] += 1
                        if ok:
                            _bg_sync_state['ok_count'] += 1
                        else:
                            _bg_sync_state['failed'] += 1

            workers = max(1, min(int(max_workers), len(nvrs)))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(_one, nvrs))
        except Exception as exc:
            with _bg_sync_lock:
                _bg_sync_state['error'] = str(exc)[:200]
        finally:
            connection.close()
            with _bg_sync_lock:
                _bg_sync_state['running'] = False
                _bg_sync_state['finished_at'] = timezone.localtime(timezone.now()).isoformat()

    t = threading.Thread(target=_run_job, name='NVRSyncAllThread', daemon=True)
    t.start()
    return True, snapshot
