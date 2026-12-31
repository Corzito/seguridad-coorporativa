"""
Script de prueba (SOLO LECTURA) para consultar un NVR/DVR Hikvision via ISAPI.
No guarda credenciales en disco ni modifica configuracion del equipo.

Uso interactivo (te pide IP, puerto, usuario y contraseña):
    .\\venv\\Scripts\\python.exe probar_nvr.py

Uso por parámetros:
    .\\venv\\Scripts\\python.exe probar_nvr.py --host 177.93.45.12 --port 5902
    .\\venv\\Scripts\\python.exe probar_nvr.py --url http://191.102.86.90:5496
"""
import argparse
import getpass
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests
from requests.auth import HTTPDigestAuth
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def strip_ns(tag):
    return tag.split("}", 1)[1] if "}" in tag else tag


def parse_xml(text):
    root = ET.fromstring(text)
    for elem in root.iter():
        elem.tag = strip_ns(elem.tag)
    return root


def find_text(elem, path, default="—"):
    node = elem.find(path)
    if node is not None and node.text and node.text.strip():
        return node.text.strip()
    return default


def isapi_get(session, base_url, path, timeout=8):
    url = f"{base_url}{path}"
    try:
        resp = session.get(url, timeout=timeout, verify=False)
        return resp
    except requests.exceptions.RequestException as exc:
        print(f"  [ERROR] {path}: {exc}")
        return None


def search_track_date(session, base_url, track_id, start_iso, end_iso, order="asc", timeout=10):
    """
    Busca 1 segmento de grabacion en un track (solo lectura).
    order='asc' busca el mas antiguo; order='desc' se simula con ventana reciente.
    """
    search_id = str(uuid.uuid4()).upper()
    xml_body = f"""<?xml version="1.0" encoding="utf-8"?>
<CMSearchDescription>
  <searchID>{search_id}</searchID>
  <trackList>
    <trackID>{track_id}</trackID>
  </trackList>
  <timeSpanList>
    <timeSpan>
      <startTime>{start_iso}</startTime>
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
            data=xml_body.encode("utf-8"),
            headers={"Content-Type": "application/xml"},
            timeout=timeout,
            verify=False,
        )
        if resp.status_code != 200:
            return None, f"HTTP {resp.status_code}"
        root = parse_xml(resp.text)
        num_matches = int(find_text(root, "numOfMatches", "0"))
        if num_matches == 0:
            return None, "Sin grabaciones en el rango"
        match = root.find(".//searchMatchItem/timeSpan")
        if match is None:
            return None, "Sin timeSpan"
        return {
            "start": find_text(match, "startTime"),
            "end": find_text(match, "endTime"),
        }, None
    except Exception as exc:
        return None, str(exc)


def mb_to_gb(val):
    try:
        return f"{float(val) / 1024:.1f} GB"
    except (TypeError, ValueError):
        return str(val)


def fmt_uptime(seconds):
    try:
        secs = int(float(seconds))
    except (TypeError, ValueError):
        return str(seconds)
    days, rem = divmod(secs, 86400)
    hrs, rem = divmod(rem, 3600)
    mins, s = divmod(rem, 60)
    return f"{days}d {hrs:02d}:{mins:02d}:{s:02d}"


def resolve_base_url(args):
    """Construye la URL base desde argumentos CLI o pidiendo IP y puerto al usuario."""
    if args.url:
        raw = args.url.strip()
        if "://" not in raw:
            raw = f"{args.protocol}://{raw}"
        return raw.rstrip("/")

    host = (args.host or "").strip()
    port = args.port
    protocol = (args.protocol or "http").strip().lower()

    if not host:
        raw_input = input("IP / Host del NVR (ej: 177.93.45.12 o http://ip:puerto): ").strip()
        if not raw_input:
            raise ValueError("Debes ingresar una IP o host válido.")
        if raw_input.startswith(("http://", "https://")):
            return raw_input.rstrip("/")
        if ":" in raw_input and raw_input.count(":") == 1:
            host, port_str = raw_input.split(":", 1)
            host = host.strip()
            if port_str.strip().isdigit():
                port = int(port_str.strip())
        else:
            host = raw_input

    if port is None:
        port_in = input("Puerto [80]: ").strip()
        if not port_in:
            port = 80
        elif port_in.isdigit() and 1 <= int(port_in) <= 65535:
            port = int(port_in)
        else:
            raise ValueError("Puerto inválido (debe estar entre 1 y 65535).")
    elif not (1 <= port <= 65535):
        raise ValueError("Puerto inválido (debe estar entre 1 y 65535).")

    if not args.protocol_explicit and not args.host:
        proto_in = input("Protocolo (http/https) [http]: ").strip().lower()
        if proto_in in ("http", "https"):
            protocol = proto_in
        elif proto_in:
            raise ValueError("Protocolo inválido (usa http o https).")

    return f"{protocol}://{host}:{port}"


def main():
    parser = argparse.ArgumentParser(description="Inspector ISAPI solo lectura para NVR Hikvision")
    parser.add_argument("--url", help="URL completa del NVR (ej: http://177.93.45.12:5902)")
    parser.add_argument("--host", help="IP o dominio del NVR")
    parser.add_argument("--port", type=int, help="Puerto HTTP/HTTPS del NVR")
    parser.add_argument("--protocol", choices=["http", "https"], default=None, help="Protocolo (por defecto: http)")
    args = parser.parse_args()
    args.protocol_explicit = args.protocol is not None
    if args.protocol is None:
        args.protocol = "http"

    try:
        base_url = resolve_base_url(args)
    except ValueError as exc:
        print(f"[ERROR] {exc}")
        return

    print(f"\n=== Inspección ISAPI (solo lectura): {base_url} ===")
    user = input("Usuario NVR: ").strip()
    password = getpass.getpass("Contraseña NVR (oculta): ")

    session = requests.Session()
    session.auth = HTTPDigestAuth(user, password)

    # 1. Info del dispositivo
    print("\n[1] INFORMACION DEL EQUIPO (/ISAPI/System/deviceInfo)")
    r = isapi_get(session, base_url, "/ISAPI/System/deviceInfo")
    if r is None:
        return
    if r.status_code == 401:
        print("  [ERROR 401] Usuario o contraseña incorrectos (o ISAPI no permite Digest).")
        return
    if r.status_code != 200:
        print(f"  [HTTP {r.status_code}] {r.text[:250]}")
    else:
        root = parse_xml(r.text)
        for field, label in [
            ("deviceName", "Nombre"),
            ("model", "Modelo"),
            ("deviceType", "Tipo"),
            ("serialNumber", "Serial"),
            ("firmwareVersion", "Firmware"),
            ("firmwareReleasedDate", "Fecha FW"),
            ("macAddress", "MAC"),
        ]:
            print(f"  {label:12}: {find_text(root, field)}")

    # 2. Estado / Uptime / CPU / RAM
    print("\n[2] ESTADO DEL SISTEMA (/ISAPI/System/status)")
    r = isapi_get(session, base_url, "/ISAPI/System/status")
    if r and r.status_code == 200:
        root = parse_xml(r.text)
        print(f"  Uptime      : {fmt_uptime(find_text(root, 'deviceUpTime'))}")
        print(f"  CPU         : {find_text(root, './/cpuUtilization')}%")
        mem_use = find_text(root, ".//memoryUsage")
        mem_avail = find_text(root, ".//memoryAvailable")
        print(f"  Memoria     : usada={mem_use} | disponible={mem_avail}")
    elif r is not None:
        print(f"  [HTTP {r.status_code}]")

    # 3. Hora del NVR
    print("\n[3] RELOJ DEL NVR (/ISAPI/System/time)")
    r = isapi_get(session, base_url, "/ISAPI/System/time")
    if r and r.status_code == 200:
        root = parse_xml(r.text)
        print(f"  Hora local  : {find_text(root, 'localTime')}")
        print(f"  Modo        : {find_text(root, 'timeMode')}")
        print(f"  Zona horaria: {find_text(root, 'timeZone')}")
    elif r is not None:
        print(f"  [HTTP {r.status_code}]")

    # 4. Discos duros
    print("\n[4] DISCOS DUROS (/ISAPI/ContentMgmt/Storage/hdd)")
    r = isapi_get(session, base_url, "/ISAPI/ContentMgmt/Storage/hdd")
    if r and r.status_code == 200:
        root = parse_xml(r.text)
        hdds = root.findall(".//hdd")
        if not hdds:
            print("  (Sin discos reportados)")
        for h in hdds:
            hid = find_text(h, "id")
            name = find_text(h, "hddName")
            status = find_text(h, "status")
            cap = mb_to_gb(find_text(h, "capacity"))
            free = mb_to_gb(find_text(h, "freeSpace"))
            print(f"  HDD {hid} ({name}) | estado={status} | total={cap} | libre={free}")
    elif r is not None:
        print(f"  [HTTP {r.status_code}]")

    # 5. Canales IP y su estado
    print("\n[5] CANALES / CAMARAS IP")
    channels_info = {}
    r_ch = isapi_get(session, base_url, "/ISAPI/ContentMgmt/InputProxy/channels")
    if r_ch and r_ch.status_code == 200:
        root = parse_xml(r_ch.text)
        for ch in root.findall(".//InputProxyChannel"):
            cid = find_text(ch, "id")
            channels_info[cid] = {
                "name": find_text(ch, "name"),
                "ip": find_text(ch, ".//ipAddress"),
                "online": "?",
            }

    r_st = isapi_get(session, base_url, "/ISAPI/ContentMgmt/InputProxy/channels/status")
    if r_st and r_st.status_code == 200:
        root = parse_xml(r_st.text)
        for st in root.findall(".//InputProxyChannelStatus"):
            cid = find_text(st, "id")
            online = find_text(st, "online")
            ip = find_text(st, ".//ipAddress")
            if cid not in channels_info:
                channels_info[cid] = {"name": f"Canal {cid}", "ip": ip, "online": online}
            else:
                channels_info[cid]["online"] = online
                if channels_info[cid]["ip"] == "—":
                    channels_info[cid]["ip"] = ip

    if channels_info:
        online_count = sum(1 for v in channels_info.values() if v["online"].lower() == "true")
        print(f"  Total canales IP: {len(channels_info)} | Online: {online_count} | Offline: {len(channels_info) - online_count}")
        for cid in sorted(channels_info, key=lambda x: int(x) if x.isdigit() else 9999):
            info = channels_info[cid]
            estado = "ONLINE " if info["online"].lower() == "true" else "OFFLINE"
            print(f"  CH {cid:>2} | {estado} | {info['ip']:15} | {info['name']}")
    else:
        # Fallback para DVR analogos
        r_an = isapi_get(session, base_url, "/ISAPI/System/Video/inputs/channels")
        if r_an and r_an.status_code == 200:
            root = parse_xml(r_an.text)
            vch = root.findall(".//VideoInputChannel")
            print(f"  Canales analógicos detectados: {len(vch)}")
            for ch in vch[:32]:
                print(f"  CH {find_text(ch, 'id'):>2} | {find_text(ch, 'name')} | {find_text(ch, 'videoFormat')}")
        else:
            print("  (No se encontraron canales IP ni analógicos)")

    # 6. Tracks de grabacion y prueba de retencion real
    print("\n[6] GRABACIONES / RETENCION (/ISAPI/ContentMgmt/record/tracks)")
    r_tr = isapi_get(session, base_url, "/ISAPI/ContentMgmt/record/tracks")
    tracks = []
    if r_tr and r_tr.status_code == 200:
        root = parse_xml(r_tr.text)
        for tr in root.findall(".//Track"):
            tid = find_text(tr, "id")
            if tid != "—":
                tracks.append(tid)
        print(f"  Tracks de grabación encontrados: {len(tracks)} -> {tracks[:10]}")
    elif r_tr is not None:
        print(f"  [HTTP {r_tr.status_code}]")

    if tracks:
        print("\n[7] PRUEBA DE GRABACION MAS ANTIGUA (primeros 3 tracks)")
        now_utc = datetime.now(timezone.utc)
        end_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        start_iso = "2020-01-01T00:00:00Z"
        for tid in tracks[:3]:
            res, err = search_track_date(session, base_url, tid, start_iso, end_iso)
            if res:
                dias = "—"
                try:
                    dt_start = datetime.fromisoformat(res["start"].replace("Z", "+00:00"))
                    dias = f"{(now_utc - dt_start).days} días"
                except Exception:
                    pass
                print(f"  Track {tid}: primera grabación={res['start']} | antigüedad={dias}")
            else:
                print(f"  Track {tid}: {err}")

    print("\n=== Fin de la inspección ===")


if __name__ == "__main__":
    main()
