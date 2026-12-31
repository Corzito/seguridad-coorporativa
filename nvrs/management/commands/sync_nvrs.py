import threading
import time
from datetime import datetime

from django.core.management.base import BaseCommand
from django.db import connection

from nvrs.services import sync_nvrs_batch


class Command(BaseCommand):

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')
        parser.add_argument('--interval', type=int, default=300)
        parser.add_argument('--workers', type=int, default=6)
        parser.add_argument('--retention-workers', type=int, default=3)
        parser.add_argument('--retention-batch', type=int, default=15)
        parser.add_argument('--retention-hours', type=int, default=12)
        parser.add_argument('--full', action='store_true')

    def _log(self, msg):
        ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.stdout.write(f"[{ts}] {msg}")
        self.stdout.flush()

    def _run_once(self, opts, stop_event=None, force_retention=False):
        try:
            stats = sync_nvrs_batch(
                fast_workers=opts['workers'],
                retention_workers=opts['retention_workers'],
                retention_batch=opts['retention_batch'],
                retention_interval_hours=opts['retention_hours'],
                force_retention=force_retention,
                stop_event=stop_event,
                log_fn=self._log,
            )
            self._log(
                f"[NVR] Ciclo completado: {stats['ok']}/{stats['total']} ok, "
                f"{stats['failed']} con error, {stats['retention_checked']} con retención."
            )
        finally:
            connection.close()

    def handle(self, *args, **options):
        if not options['loop']:
            self._run_once(options, force_retention=options['full'])
            return

        stop_event = threading.Event()
        interval = max(30, int(options['interval']))
        self._log(
            f"[NVR] Iniciando sync automática (intervalo={interval}s, "
            f"workers={options['workers']}, lote_retención={options['retention_batch']}, "
            f"retención_cada={options['retention_hours']}h)"
        )
        try:
            first = True
            while not stop_event.is_set():
                started = time.monotonic()
                self._run_once(options, stop_event=stop_event, force_retention=bool(first and options['full']))
                first = False
                elapsed = time.monotonic() - started
                sleep_for = max(5, int(interval - elapsed))
                for _ in range(sleep_for):
                    if stop_event.is_set():
                        break
                    time.sleep(1)
        except KeyboardInterrupt:
            stop_event.set()
            self._log("[NVR] Sync automática detenida.")
