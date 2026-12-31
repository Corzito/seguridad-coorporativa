import threading
import uuid
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone as dt_timezone

import requests
import urllib3
from requests.auth import HTTPDigestAuth

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

_snapshot_local = threading.local()
_stream_suffix_cache = {}
_stream_suffix_lock = threading.Lock()


def _strip_ns(tag):
    return tag.split('}', 1)[1] if '}' in tag else tag


def _parse_xml(text):
    root = ET.fromstring(text)
    for elem in root.iter():
        elem.tag = _strip_ns(elem.tag)
    return root


def _find_text(elem, path, default=''):
    node = elem.find(path)
    if node is not None and node.text and node.text.strip():
        return node.text.strip()
    return default


def _to_float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default=None):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _build_session(nvr):
    username = (nvr.username or '').strip() or 'admin'
    password = nvr.get_plain_password()
    session = requests.Session()
    session.auth = HTTPDigestAuth(username, password)
    return session


def _search_oldest_recording(session, base_url, track_id, end_iso, timeout=10):
    search_id = str(uuid.uuid4()).upper()
    xml_body = f"""<?xml version="1.0" encoding="utf-8"?>
<CMSearchDescription>
  <searchID>{search_id}</searchID>
  <trackList>
    <trackID>{track_id}</trackID>
  </trackList>
  <timeSpanList>
    <timeSpan>
      <startTime>2020-01-01T00:00:00Z</startTime>
      <endTime>{end_iso}</endTime>
    </timeSpan>
  </timeSpanList>
  <maxResults>1</maxResults>
  <searchResultPostion>0</searchResultPostion>
  <metadataList>
    <metadataDescriptor>//recordType.meta.std-cgi.com</metadataDescriptor>
  </metadataList>
</CMSearchDescription>"""
    try:
        resp = session.post(
            f"{base_url}/ISAPI/ContentMgmt/search",
            data=xml_body.encode('utf-8'),
            headers={'Content-Type': 'application/xml'},
            timeout=timeout,
            verify=False,
        )
        if resp.status_code != 200:
            return None
        root = _parse_xml(resp.text)
        matches = _to_int(_find_text(root, 'numOfMatches', '0'), 0)
        if not matches:
            return None
        start_str = _find_text(root, './/searchMatchItem/timeSpan/startTime')
        if not start_str:
            return None
        return datetime.fromisoformat(start_str.replace('Z', '+00:00'))
    except Exception:
        return None


def fetch_nvr_snapshot(nvr, include_retention=True, timeout=8):
    ip = (nvr.host or '').strip()
    port = int(nvr.port or 0)
    password = nvr.get_plain_password()

    if not ip or port <= 0:
        return {'ok': False, 'status': 'error', 'error': 'El NVR no tiene IP/host o puerto válido.'}
    if not password:
        return {'ok': False, 'status': 'error', 'error': 'El NVR no tiene contraseña configurada.'}

    base_url = nvr.base_url
    session = _build_session(nvr)

    try:
        r_info = session.get(f"{base_url}/ISAPI/System/deviceInfo", timeout=timeout, verify=False)
        if r_info.status_code == 401:
            return {'ok': False, 'status': 'error', 'error': 'Credenciales rechazadas por el NVR (HTTP 401).'}
        if r_info.status_code == 403:
            return {'ok': False, 'status': 'error', 'error': 'Usuario sin permisos ISAPI en el NVR (HTTP 403).'}
        if r_info.status_code != 200:
            return {'ok': False, 'status': 'error', 'error': f'Respuesta inesperada del NVR (HTTP {r_info.status_code}).'}

        info_root = _parse_xml(r_info.text)
        device_info = {
            'modelo': _find_text(info_root, 'model'),
            'serial': _find_text(info_root, 'serialNumber'),
            'firmware': _find_text(info_root, 'firmwareVersion'),
            'mac': _find_text(info_root, 'macAddress'),
        }

        uptime_seg = None
        ram_usada_mb = None
        ram_total_mb = None
        try:
            r_status = session.get(f"{base_url}/ISAPI/System/status", timeout=timeout, verify=False)
            if r_status.status_code == 200:
                st_root = _parse_xml(r_status.text)
                uptime_seg = _to_int(_find_text(st_root, 'deviceUpTime'))
                mem_used = _to_float(_find_text(st_root, './/memoryUsage'))
                mem_avail = _to_float(_find_text(st_root, './/memoryAvailable'))
                if mem_used is not None:
                    ram_usada_mb = round(mem_used, 1)
                if mem_used is not None and mem_avail is not None:
                    ram_total_mb = round(mem_used + mem_avail, 1)
        except Exception:
            pass

        hora_nvr = ''
        modo_hora = ''
        try:
            r_time = session.get(f"{base_url}/ISAPI/System/time", timeout=timeout, verify=False)
            if r_time.status_code == 200:
                tm_root = _parse_xml(r_time.text)
                hora_nvr = _find_text(tm_root, 'localTime')
                modo_hora = _find_text(tm_root, 'timeMode')
        except Exception:
            pass

        discos = []
        try:
            r_hdd = session.get(f"{base_url}/ISAPI/ContentMgmt/Storage/hdd", timeout=timeout, verify=False)
            if r_hdd.status_code == 200:
                hdd_root = _parse_xml(r_hdd.text)
                for h in hdd_root.findall('.//hdd'):
                    hid = _to_int(_find_text(h, 'id'))
                    if hid is None:
                        continue
                    cap_mb = _to_float(_find_text(h, 'capacity'), 0.0) or 0.0
                    free_mb = _to_float(_find_text(h, 'freeSpace'), 0.0) or 0.0
                    discos.append({
                        'hdd_id': hid,
                        'nombre': _find_text(h, 'hddName') or f"HDD {hid}",
                        'estado': _find_text(h, 'status') or 'unknown',
                        'capacidad_gb': round(cap_mb / 1024.0, 1),
                        'libre_gb': round(free_mb / 1024.0, 1),
                    })
        except Exception:
            pass

        channels_map = {}
        try:
            r_ch = session.get(f"{base_url}/ISAPI/ContentMgmt/InputProxy/channels", timeout=timeout, verify=False)
            if r_ch.status_code == 200:
                ch_root = _parse_xml(r_ch.text)
                for ch in ch_root.findall('.//InputProxyChannel'):
                    cid = _to_int(_find_text(ch, 'id'))
                    if cid is None:
                        continue
                    channels_map[cid] = {
                        'channel_id': cid,
                        'nombre': _find_text(ch, 'name') or f"Canal {cid}",
                        'ip': _find_text(ch, './/ipAddress'),
                        'online': False,
                        'track_id': '',
                        'primera_grabacion': None,
                        'dias_retencion': None,
                    }
        except Exception:
            pass

        try:
            r_st = session.get(f"{base_url}/ISAPI/ContentMgmt/InputProxy/channels/status", timeout=timeout, verify=False)
            if r_st.status_code == 200:
                st_root = _parse_xml(r_st.text)
                for st in st_root.findall('.//InputProxyChannelStatus'):
                    cid = _to_int(_find_text(st, 'id'))
                    if cid is None:
                        continue
                    online = _find_text(st, 'online').lower() == 'true'
                    ip_ch = _find_text(st, './/ipAddress')
                    if cid not in channels_map:
                        channels_map[cid] = {
                            'channel_id': cid,
                            'nombre': f"Canal {cid}",
                            'ip': ip_ch,
                            'online': online,
                            'track_id': '',
                            'primera_grabacion': None,
                            'dias_retencion': None,
                        }
                    else:
                        channels_map[cid]['online'] = online
                        if not channels_map[cid]['ip'] and ip_ch:
                            channels_map[cid]['ip'] = ip_ch
        except Exception:
            pass

        if not channels_map:
            try:
                r_an = session.get(f"{base_url}/ISAPI/System/Video/inputs/channels", timeout=timeout, verify=False)
                if r_an.status_code == 200:
                    an_root = _parse_xml(r_an.text)
                    for ch in an_root.findall('.//VideoInputChannel'):
                        cid = _to_int(_find_text(ch, 'id'))
                        if cid is None:
                            continue
                        channels_map[cid] = {
                            'channel_id': cid,
                            'nombre': _find_text(ch, 'name') or f"Canal {cid}",
                            'ip': 'Analógico',
                            'online': _find_text(ch, 'resDesc', '').upper() != 'NO VIDEO',
                            'track_id': '',
                            'primera_grabacion': None,
                            'dias_retencion': None,
                        }
            except Exception:
                pass

        track_to_channel = {}
        try:
            r_tr = session.get(f"{base_url}/ISAPI/ContentMgmt/record/tracks", timeout=timeout, verify=False)
            if r_tr.status_code == 200:
                tr_root = _parse_xml(r_tr.text)
                for tr in tr_root.findall('.//Track'):
                    tid = _find_text(tr, 'id')
                    tid_int = _to_int(tid)
                    if not tid or tid_int is None:
                        continue
                    cid = tid_int // 100
                    if cid in channels_map and (not channels_map[cid]['track_id'] or tid.endswith('01')):
                        channels_map[cid]['track_id'] = tid
                        track_to_channel[tid] = cid
        except Exception:
            pass

        if include_retention and track_to_channel:
            now_utc = datetime.now(dt_timezone.utc)
            end_iso = now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')

            def _fetch_one(item):
                tid, cid = item
                dt_start = _search_oldest_recording(session, base_url, tid, end_iso, timeout=10)
                return cid, dt_start

            with ThreadPoolExecutor(max_workers=min(4, len(track_to_channel))) as pool:
                for cid, dt_start in pool.map(_fetch_one, track_to_channel.items()):
                    if dt_start is not None and cid in channels_map:
                        channels_map[cid]['primera_grabacion'] = dt_start
                        channels_map[cid]['dias_retencion'] = max(0, (now_utc - dt_start).days)

        canales = [channels_map[k] for k in sorted(channels_map)]
        return {
            'ok': True,
            'status': 'online',
            'device': device_info,
            'uptime_segundos': uptime_seg,
            'ram_usada_mb': ram_usada_mb,
            'ram_total_mb': ram_total_mb,
            'hora_nvr': hora_nvr,
            'modo_hora': modo_hora,
            'discos': discos,
            'canales': canales,
        }

    except requests.exceptions.Timeout:
        return {'ok': False, 'status': 'offline', 'error': f'Tiempo de espera agotado ({timeout}s) conectando al NVR.'}
    except requests.exceptions.ConnectionError:
        return {'ok': False, 'status': 'offline', 'error': 'No se pudo conectar al NVR (revisa IP, puerto o red).'}
    except ET.ParseError:
        return {'ok': False, 'status': 'error', 'error': 'El equipo respondió un formato XML no válido (verifica que sea Hikvision ISAPI).'}
    except Exception as exc:
        return {'ok': False, 'status': 'error', 'error': f'Error consultando el NVR: {str(exc)[:180]}'}
    finally:
        session.close()


def _get_snapshot_session(nvr):
    username = (nvr.username or '').strip() or 'admin'
    password = nvr.get_plain_password()
    key = (nvr.base_url, username, password)
    cache = getattr(_snapshot_local, 'sessions', None)
    if cache is None:
        cache = {}
        _snapshot_local.sessions = cache
    session = cache.get(key)
    if session is None:
        if len(cache) > 8:
            for old in cache.values():
                try:
                    old.close()
                except Exception:
                    pass
            cache.clear()
        session = requests.Session()
        session.auth = HTTPDigestAuth(username, password)
        cache[key] = session
    return session, key


def _drop_snapshot_session(key):
    cache = getattr(_snapshot_local, 'sessions', None)
    if not cache:
        return
    session = cache.pop(key, None)
    if session is not None:
        try:
            session.close()
        except Exception:
            pass


def fetch_channel_snapshot(nvr, channel_id, timeout=5):
    password = nvr.get_plain_password()
    if not password:
        return None, None, 'El NVR no tiene contraseña configurada.'

    ch = int(channel_id)
    cache_key = (nvr.base_url, ch)
    with _stream_suffix_lock:
        preferred = _stream_suffix_cache.get(cache_key)
    suffixes = (preferred, '01' if preferred == '02' else '02') if preferred else ('02', '01')

    session, session_key = _get_snapshot_session(nvr)
    try:
        for suffix in suffixes:
            stream_id = f"{ch}{suffix}"
            url = f"{nvr.base_url}/ISAPI/Streaming/channels/{stream_id}/picture"
            resp = session.get(url, timeout=timeout, verify=False)
            if resp.status_code == 200 and resp.content:
                ctype = resp.headers.get('Content-Type', 'image/jpeg')
                if 'image' in ctype.lower() or resp.content[:2] == b'\xff\xd8':
                    with _stream_suffix_lock:
                        _stream_suffix_cache[cache_key] = suffix
                    return resp.content, 'image/jpeg', None
            if resp.status_code == 401:
                _drop_snapshot_session(session_key)
                return None, None, 'Credenciales rechazadas por el NVR (HTTP 401).'
        return None, None, 'No se pudo obtener captura para este canal.'
    except requests.exceptions.Timeout:
        _drop_snapshot_session(session_key)
        return None, None, f'Tiempo de espera agotado ({timeout}s) obteniendo captura.'
    except requests.exceptions.RequestException as exc:
        _drop_snapshot_session(session_key)
        return None, None, f'Error conectando al NVR: {str(exc)[:160]}'
