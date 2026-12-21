import base64
import hashlib
import socket
import threading
import requests
import urllib3
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

ENC_PREFIX = "enc::"


def _get_fernet():
    """Deriva una clave Fernet válida de 32 bytes a partir de settings.SECRET_KEY."""
    digest = hashlib.sha256(settings.SECRET_KEY.encode('utf-8')).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_password(raw_password):
    """Cifra una contraseña en texto plano usando Fernet + SECRET_KEY."""
    if not raw_password:
        return ''
    val = str(raw_password)
    if val.startswith(ENC_PREFIX):
        return val
    token = _get_fernet().encrypt(val.encode('utf-8')).decode('utf-8')
    return f"{ENC_PREFIX}{token}"


def decrypt_password(stored_password):
    """Descifra una contraseña almacenada; si estaba en texto plano, la retorna tal cual."""
    if not stored_password:
        return ''
    val = str(stored_password)
    if not val.startswith(ENC_PREFIX):
        return val
    try:
        token = val[len(ENC_PREFIX):].encode('utf-8')
        return _get_fernet().decrypt(token).decode('utf-8')
    except (InvalidToken, Exception):
        return ''


def check_radioenlace_status(radio, timeout=3):
    """
    Verifica si el radioenlace responde mediante conexión TCP directa a su IP y puerto.
    Evita handshakes HTTP/TLS innecesarios y el doble timeout en antenas caídas.
    """
    ip = (radio.publicIP or '').strip()
    port = int(radio.port or 0)
    if not ip or port <= 0:
        return 'Offline'

    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return 'Online'
    except Exception:
        return 'Offline'


def send_radio_telegram_alert(radio, new_state):
    from panel.models import AlertConfig
    try:
        cfg = AlertConfig.objects.filter(device=None).first()
        if not cfg or not cfg.notify_on_offline:
            return False
        token = (cfg.telegram_bot_token or '').strip()
        chat_id = (cfg.telegram_chat_id or '').strip()
        if not token or not chat_id:
            return False

        ip_port = f"{radio.publicIP}:{radio.port}" if radio.port else (radio.publicIP or 'Sin IP')
        if new_state == 'Offline':
            text = (
                f"⚠️ *RADIOENLACE DESCONECTADO*\n"
                f"• *Zona:* {radio.zone}\n"
                f"• *Área:* {radio.area}\n"
                f"• *Destino:* `{radio.protocol}://{ip_port}`"
            )
        else:
            text = (
                f"✅ *RADIOENLACE EN LÍNEA*\n"
                f"• *Zona:* {radio.zone}\n"
                f"• *Área:* {radio.area}\n"
                f"• *Destino:* `{radio.protocol}://{ip_port}`"
            )

        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                'chat_id': chat_id,
                'text': text,
                'parse_mode': 'Markdown',
            },
            timeout=5,
        )
        return True
    except Exception as e:
        print(f"[RADIOENLACE] Error enviando alerta Telegram: {e}")
        return False


def update_radioenlace_state(radio, new_state, notify=True):
    """
    Actualiza el estado de un Radioenlace, registra la marca de tiempo del cambio
    y abre/cierra eventos de caída (RadioEvent) en la base de datos.
    Retorna True si el estado cambió.
    """
    from django.utils import timezone
    from panel.models import RadioEvent

    now = timezone.now()
    if radio.state_changed_at is None:
        radio.state_changed_at = now
        if radio.state == new_state:
            radio.save(update_fields=['state_changed_at'])
            return False

    if radio.state == new_state:
        return False

    radio.state = new_state
    radio.state_changed_at = now
    radio.save(update_fields=['state', 'state_changed_at'])

    if new_state == 'Offline':
        open_ev = RadioEvent.objects.filter(
            radioenlace=radio,
            event_type='offline',
            ended_at__isnull=True,
        ).first()
        if not open_ev:
            RadioEvent.objects.create(
                radioenlace=radio,
                event_type='offline',
                started_at=now,
                detail=f"Sin respuesta en {radio.protocol}://{radio.publicIP or 'Sin IP'}:{radio.port}",
            )
    elif new_state == 'Online':
        open_events = RadioEvent.objects.filter(
            radioenlace=radio,
            event_type='offline',
            ended_at__isnull=True,
        )
        for ev in open_events:
            ev.ended_at = now
            ev.duration_seconds = max(0, int((now - ev.started_at).total_seconds()))
            ev.save(update_fields=['ended_at', 'duration_seconds'])

    if notify:
        send_radio_telegram_alert(radio, new_state)

    return True


def _format_uptime(seconds):
    """Convierte segundos de uptime a formato legible (ej. '2d 03:26:21')."""
    try:
        secs = max(0, int(seconds or 0))
    except (TypeError, ValueError):
        return '—'
    days, rem = divmod(secs, 86400)
    hrs, rem = divmod(rem, 3600)
    mins, s = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hrs:02d}:{mins:02d}:{s:02d}"
    return f"{hrs:02d}:{mins:02d}:{s:02d}"


def _format_capacity_mbps(kbps_or_mbps):
    """Formatea capacidad de airOS (normalmente en kbps) a Mbps legible."""
    if kbps_or_mbps is None:
        return '—'
    try:
        val = float(kbps_or_mbps)
    except (TypeError, ValueError):
        return '—'
    if val <= 0:
        return '0 Mbps'
    # airOS 8 suele reportar capacidad en kbps (ej. 85300 = 85.3 Mbps)
    mbps = val / 1000.0 if val > 1000 else val
    return f"{mbps:.1f} Mbps"


_AIROS_SESSIONS = {}
_AIROS_SESSION_LOCK = threading.Lock()


def _airos_login(base_url, username, password, timeout=6):
    """Autentica una nueva sesión contra airOS 8 (/api/auth) o airOS 5/6 (/login.cgi)."""
    session = requests.Session()
    headers = {}

    auth_resp = session.post(
        f"{base_url}/api/auth",
        json={'username': username, 'password': password},
        timeout=timeout,
        verify=False,
        allow_redirects=False,
    )
    if auth_resp.status_code in (400, 415):
        auth_resp = session.post(
            f"{base_url}/api/auth",
            data={'username': username, 'password': password},
            timeout=timeout,
            verify=False,
            allow_redirects=False,
        )

    if auth_resp.status_code in (301, 302, 303, 307, 308, 404, 405):
        # airOS 5/6: requiere cookie inicial de /login.cgi y POST multipart/form-data
        session.get(f"{base_url}/login.cgi", timeout=timeout, verify=False)
        auth_resp = session.post(
            f"{base_url}/login.cgi",
            files={
                'username': (None, username),
                'password': (None, password),
                'uri': (None, '/status.cgi'),
            },
            timeout=timeout,
            verify=False,
            allow_redirects=True,
        )
        if auth_resp.status_code in (401, 403):
            return None, None, 'Usuario o contraseña incorrectos en la antena.'

        # Si el firmware no aceptó multipart, reintentar con form urlencoded
        is_json = False
        try:
            auth_resp.json()
            is_json = True
        except ValueError:
            probe = session.get(f"{base_url}/status.cgi", timeout=timeout, verify=False)
            try:
                probe.json()
                is_json = True
            except ValueError:
                is_json = False

        if not is_json:
            auth_resp = session.post(
                f"{base_url}/login.cgi",
                data={'username': username, 'password': password, 'uri': '/status.cgi'},
                timeout=timeout,
                verify=False,
                allow_redirects=True,
            )
            if auth_resp.status_code in (401, 403):
                return None, None, 'Usuario o contraseña incorrectos en la antena.'
    elif auth_resp.status_code in (401, 403):
        return None, None, 'Usuario o contraseña incorrectos en la antena.'
    elif auth_resp.status_code >= 400:
        return None, None, f'La antena rechazó el acceso (HTTP {auth_resp.status_code}).'

    csrf_id = auth_resp.headers.get('X-CSRF-ID')
    if csrf_id:
        headers['X-CSRF-ID'] = csrf_id

    return session, headers, None


def fetch_airos_status(radio, timeout=6):
    """
    Reutiliza la sesión autenticada de la antena Ubiquiti (airOS 8 / airOS 5-6)
    para consultar /status.cgi en vivo sin saturar con logins repetidos.
    """
    ip = (radio.publicIP or '').strip()
    port = int(radio.port or 0)
    username = (radio.username or '').strip() or 'ubnt'
    password = radio.get_plain_password()

    if not ip or port <= 0:
        return {'ok': False, 'error': 'El radioenlace no tiene IP pública o puerto configurado.'}
    if not password:
        return {'ok': False, 'error': 'Este radioenlace no tiene contraseña guardada.'}

    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    base_url = f"{radio.protocol}://{ip}:{port}"
    cred_sig = (base_url, username, radio.password)

    with _AIROS_SESSION_LOCK:
        cached = _AIROS_SESSIONS.get(radio.id)

    raw = None
    active_session = None
    active_headers = {}
    try:
        # 1. Intentar reutilizar sesión existente si las credenciales no han cambiado
        if cached and cached.get('sig') == cred_sig:
            try:
                resp = cached['session'].get(
                    f"{base_url}/status.cgi",
                    headers=cached['headers'],
                    timeout=timeout,
                    verify=False,
                )
                if resp.status_code == 200:
                    raw = resp.json()
                    active_session = cached['session']
                    active_headers = cached['headers']
            except Exception:
                raw = None

            if raw is None:
                with _AIROS_SESSION_LOCK:
                    _AIROS_SESSIONS.pop(radio.id, None)

        # 2. Si no había sesión o expiró, iniciar sesión y guardar en caché
        if raw is None:
            session, headers, err = _airos_login(base_url, username, password, timeout=timeout)
            if err:
                return {'ok': False, 'error': err}

            status_resp = session.get(
                f"{base_url}/status.cgi",
                headers=headers,
                timeout=timeout,
                verify=False,
            )
            if status_resp.status_code in (401, 403):
                return {'ok': False, 'error': 'La sesión no fue autorizada por la antena (verifica credenciales).'}

            try:
                raw = status_resp.json()
            except ValueError:
                return {'ok': False, 'error': 'No fue posible ingresar a la antena (nombre de usuario o contraseña incorrectos).'}

            active_session = session
            active_headers = headers
            with _AIROS_SESSION_LOCK:
                _AIROS_SESSIONS[radio.id] = {
                    'session': session,
                    'headers': headers,
                    'sig': cred_sig,
                }

        # 3. En airOS 5/6 (ej. LiteBeam M5 v6.x), las estaciones no vienen en /status.cgi sino en /sta.cgi
        raw_stations = (raw.get('wireless', {}) or {}).get('sta') or []
        if not raw_stations and active_session is not None:
            try:
                sta_resp = active_session.get(
                    f"{base_url}/sta.cgi",
                    headers=active_headers,
                    timeout=timeout,
                    verify=False,
                )
                if sta_resp.status_code == 200:
                    sta_data = sta_resp.json()
                    if isinstance(sta_data, list):
                        raw_stations = sta_data
                    elif isinstance(sta_data, dict) and isinstance(sta_data.get('sta'), list):
                        raw_stations = sta_data['sta']
            except Exception:
                pass

    except requests.exceptions.Timeout:
        return {'ok': False, 'error': f'Tiempo de espera agotado ({timeout}s) conectando a la antena.'}
    except requests.exceptions.RequestException as e:
        return {'ok': False, 'error': f'No se pudo conectar a la antena: {str(e)}'}

    host = raw.get('host', {}) or {}
    wireless = raw.get('wireless', {}) or {}
    polling = wireless.get('polling', {}) or {}

    dist_m = wireless.get('distance')
    if dist_m is not None:
        try:
            d_val = float(dist_m)
            distance_str = f"{d_val / 1000.0:.2f} km" if d_val >= 1000 else f"{int(d_val)} m"
        except (TypeError, ValueError):
            distance_str = '—'
    else:
        distance_str = '—'

    stations = []
    for s in raw_stations:
        rem = s.get('remote', {}) or {}
        airmax = s.get('airmax', {}) or {}
        rem_airmax = rem.get('airmax', {}) or {}

        dl_raw = next((v for v in (
            airmax.get('dl_capacity'),
            airmax.get('downlink_capacity'),
            rem_airmax.get('dl_capacity'),
            s.get('dl_capacity'),
            s.get('tx_capacity'),
            s.get('tx'),
            s.get('tx_rate'),
        ) if v is not None), None)

        ul_raw = next((v for v in (
            airmax.get('ul_capacity'),
            airmax.get('uplink_capacity'),
            rem_airmax.get('ul_capacity'),
            s.get('ul_capacity'),
            s.get('rx_capacity'),
            s.get('rx'),
            s.get('rx_rate'),
        ) if v is not None), None)
        stations.append({
            'mac': s.get('mac', '—'),
            'name': rem.get('hostname') or s.get('name') or 'Estación',
            'model': rem.get('platform') or '—',
            'signal': s.get('signal'),
            'remote_signal': rem.get('signal'),
            'dl_capacity': _format_capacity_mbps(dl_raw),
            'ul_capacity': _format_capacity_mbps(ul_raw),
            'uptime': _format_uptime(s.get('uptime')),
            'lastip': s.get('lastip') or '—',
        })

    if not stations and wireless.get('apmac') and wireless.get('signal') is not None:
        stations.append({
            'mac': wireless.get('apmac', '—'),
            'name': f"AP · {wireless.get('essid') or 'Enlace'}",
            'model': 'Access Point',
            'signal': wireless.get('signal'),
            'remote_signal': None,
            'dl_capacity': _format_capacity_mbps(wireless.get('rxrate')),
            'ul_capacity': _format_capacity_mbps(wireless.get('txrate')),
            'uptime': _format_uptime(host.get('uptime')),
            'lastip': '—',
        })

    freq_val = wireless.get('frequency')
    freq_str = str(freq_val).strip() if freq_val else '—'
    if freq_str != '—' and 'mhz' not in freq_str.lower():
        freq_str = f"{freq_str} MHz"

    bw_val = wireless.get('chanbw')
    bw_str = str(bw_val).strip() if bw_val else '—'
    if bw_str != '—' and 'mhz' not in bw_str.lower():
        bw_str = f"{bw_str} MHz"

    return {
        'ok': True,
        'summary': {
            'hostname': host.get('hostname') or f"{radio.zone} - {radio.area}",
            'model': host.get('devmodel') or 'Ubiquiti',
            'firmware': host.get('fwversion') or '—',
            'uptime': _format_uptime(host.get('uptime')),
            'cpuload': host.get('cpuload'),
            'ssid': wireless.get('essid') or '—',
            'mode': wireless.get('mode') or '—',
            'frequency': freq_str,
            'chanbw': bw_str,
            'txpower': f"{wireless.get('txpower')} dBm" if wireless.get('txpower') is not None else '—',
            'noise': f"{wireless.get('noisef')} dBm" if wireless.get('noisef') is not None else '—',
            'distance': distance_str,
            'dl_capacity': _format_capacity_mbps(polling.get('dl_capacity') or wireless.get('rxrate')),
            'ul_capacity': _format_capacity_mbps(polling.get('ul_capacity') or wireless.get('txrate')),
            'stations_count': len(stations),
        },
        'stations': stations,
    }
