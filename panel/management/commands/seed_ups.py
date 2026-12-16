from datetime import timedelta
import random

from django.core.management.base import BaseCommand
from django.utils import timezone

from panel.models import AlertConfig, PowerEvent, TelemetryLog, UPSDevice


class Command(BaseCommand):
    help = "Crea datos de prueba completos para UPS, telemetria, eventos electricos y configuracion de alertas (sin usuarios ni radioenlaces)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Elimina datos previos de UPS (UPSDevice, TelemetryLog, PowerEvent, AlertConfig) antes de sembrar.",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            PowerEvent.objects.all().delete()
            TelemetryLog.objects.all().delete()
            AlertConfig.objects.all().delete()
            UPSDevice.objects.all().delete()
            self.stdout.write(self.style.WARNING("Datos anteriores de UPS eliminados."))

        ahora = timezone.now()

        ups_specs = [
            {
                "name": "UPS-01 Rack Principal",
                "location": "Bogotá Norte · Planta Principal",
                "host": "192.168.10.21",
                "port": "7660",
                "status": "online",
                "battery_nominal": 24.0,
                "battery_voltage": 26.8,
                "mins_ago_seen": 1,
                "mins_ago_changed": 320,
            },
            {
                "name": "UPS-02 NVR y Switches",
                "location": "Bogotá Norte · Bodega Central",
                "host": "192.168.10.22",
                "port": "7660",
                "status": "online",
                "battery_nominal": 12.0,
                "battery_voltage": 13.5,
                "mins_ago_seen": 1,
                "mins_ago_changed": 720,
            },
            {
                "name": "UPS-03 Boca Mina",
                "location": "Boyacá · Mina La Esperanza",
                "host": "192.168.20.15",
                "port": "7660",
                "status": "battery",
                "battery_nominal": 24.0,
                "battery_voltage": 23.4,
                "mins_ago_seen": 1,
                "mins_ago_changed": 18,
            },
            {
                "name": "UPS-04 Tolva Trituradora",
                "location": "Boyacá · Planta Trituradora",
                "host": "192.168.20.18",
                "port": "7661",
                "status": "online",
                "battery_nominal": 48.0,
                "battery_voltage": 53.6,
                "mins_ago_seen": 2,
                "mins_ago_changed": 540,
            },
            {
                "name": "UPS-05 Cuarto Frío",
                "location": "Cundinamarca · Centro Logístico Mosquera",
                "host": "192.168.30.11",
                "port": "7660",
                "status": "battery",
                "battery_nominal": 12.0,
                "battery_voltage": 11.7,
                "mins_ago_seen": 1,
                "mins_ago_changed": 35,
            },
            {
                "name": "UPS-06 Subestación",
                "location": "Antioquia · Subestación Rionegro",
                "host": "192.168.40.19",
                "port": "7660",
                "status": "offline",
                "battery_nominal": 24.0,
                "battery_voltage": 24.0,
                "mins_ago_seen": 95,
                "mins_ago_changed": 95,
            },
        ]

        devices = {}
        for spec in ups_specs:
            dev, created = UPSDevice.objects.get_or_create(
                name=spec["name"],
                defaults={
                    "location": spec["location"],
                    "host": spec["host"],
                    "port": spec["port"],
                    "is_active": True,
                    "status": spec["status"],
                    "battery_nominal": spec["battery_nominal"],
                    "battery_voltage": spec["battery_voltage"],
                    "last_seen": ahora - timedelta(minutes=spec["mins_ago_seen"]),
                    "status_changed_at": ahora - timedelta(minutes=spec["mins_ago_changed"]),
                },
            )
            if not created:
                dev.location = spec["location"]
                dev.host = spec["host"]
                dev.port = spec["port"]
                dev.status = spec["status"]
                dev.battery_nominal = spec["battery_nominal"]
                dev.battery_voltage = spec["battery_voltage"]
                dev.last_seen = ahora - timedelta(minutes=spec["mins_ago_seen"])
                dev.status_changed_at = ahora - timedelta(minutes=spec["mins_ago_changed"])
                dev.save()
            devices[spec["name"]] = dev

            AlertConfig.objects.get_or_create(
                device=dev,
                defaults={
                    "notify_on_battery": True,
                    "notify_on_restore": True,
                    "notify_on_offline": True,
                    "voltage_min_alert": 102.0,
                    "voltage_max_alert": 134.0,
                    "load_max_alert": 85.0,
                },
            )

        AlertConfig.objects.get_or_create(
            device=None,
            defaults={
                "notify_on_battery": True,
                "notify_on_restore": True,
                "notify_on_offline": True,
                "voltage_min_alert": 100.0,
                "voltage_max_alert": 135.0,
                "load_max_alert": 85.0,
            },
        )

        if TelemetryLog.objects.count() == 0:
            rng = random.Random(42)
            logs_to_create = []
            for spec in ups_specs:
                dev = devices[spec["name"]]
                base_load = rng.uniform(28.0, 62.0)
                for step in range(96, -1, -1):
                    ts = ahora - timedelta(minutes=step * 30)
                    if spec["status"] == "offline" and step < 3:
                        continue

                    in_battery = spec["status"] == "battery" and step <= 1
                    vin = 0.0 if in_battery else round(119.5 + rng.uniform(-3.2, 3.4), 1)
                    vout = round(120.0 + rng.uniform(-1.2, 1.4), 1)
                    load_pct = round(max(12.0, min(88.0, base_load + rng.uniform(-6.5, 8.5))), 1)
                    freq = round(60.0 + rng.uniform(-0.15, 0.15), 2)
                    bat_v = round(
                        spec["battery_nominal"] * (0.97 if in_battery else 1.11) + rng.uniform(-0.2, 0.25),
                        2,
                    )
                    temp = round(29.0 + (load_pct * 0.12) + rng.uniform(-1.2, 1.5), 1)
                    status_q1 = "10000000" if in_battery else "00000000"

                    logs_to_create.append(
                        TelemetryLog(
                            device=dev,
                            timestamp=ts,
                            vin=vin,
                            vin_fault=1.0 if in_battery else 0.0,
                            vout=vout,
                            load_pct=load_pct,
                            frequency=freq,
                            battery_voltage=bat_v,
                            temperature=temp,
                            status_q1=status_q1,
                            mode="battery" if in_battery else "grid",
                        )
                    )
            TelemetryLog.objects.bulk_create(logs_to_create)

        if PowerEvent.objects.count() == 0:
            events_seed = [
                ("UPS-01 Rack Principal", "battery_mode", "warning", 1440, 1412, "Corte breve de red eléctrica en sector norte."),
                ("UPS-01 Rack Principal", "grid_restored", "info", 1412, 1412, "Energía comercial restablecida normalmente."),
                ("UPS-02 NVR y Switches", "overload", "warning", 980, 965, "Pico de carga al 87% durante arranque de arreglo RAID."),
                ("UPS-04 Tolva Trituradora", "esp_disconnect", "critical", 620, 605, "Microcorte de enlace con módulo ESP32."),
                ("UPS-04 Tolva Trituradora", "esp_reconnect", "info", 605, 605, "Reconexión automática del monitor ESP32."),
                ("UPS-03 Boca Mina", "battery_mode", "critical", 430, 395, "Corte eléctrico por tormenta en bocamina."),
                ("UPS-03 Boca Mina", "grid_restored", "info", 395, 395, "Red restaurada tras maniobra en subestación."),
                ("UPS-05 Cuarto Frío", "battery_low", "emergency", 260, 240, "Nivel de batería descendió por debajo del 30%."),
                ("UPS-03 Boca Mina", "battery_mode", "critical", 18, None, "Equipo operando actualmente con respaldo de baterías."),
                ("UPS-05 Cuarto Frío", "battery_mode", "warning", 35, None, "Falla de entrada AC detectada en cuarto frío."),
                ("UPS-06 Subestación", "esp_disconnect", "critical", 95, None, "Sin respuesta TCP del controlador ESP32."),
            ]
            for dev_name, ev_type, sev, start_mins, end_mins, detail in events_seed:
                ev = PowerEvent(
                    device=devices[dev_name],
                    event_type=ev_type,
                    severity=sev,
                    started_at=ahora - timedelta(minutes=start_mins),
                    ended_at=(ahora - timedelta(minutes=end_mins)) if end_mins is not None else None,
                    detail=detail,
                    notified=True,
                )
                ev.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed UPS completado: {UPSDevice.objects.count()} UPS, "
                f"{TelemetryLog.objects.count()} lecturas de telemetria, "
                f"{PowerEvent.objects.count()} eventos electricos, "
                f"{AlertConfig.objects.count()} configuraciones de alerta."
            )
        )
