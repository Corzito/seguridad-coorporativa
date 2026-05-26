from django.core.management.base import BaseCommand
from Coorporativa.models import Camara, Planta, Ubicacion


class Command(BaseCommand):
    help = 'Limpia camaras y ubicaciones/plantas basura (nombres numericos). Deja las 9 ubicaciones reales.'

    def handle(self, *args, **options):
        # 1) Borrar TODAS las camaras
        total_cam = Camara.objects.count()
        Camara.objects.all().delete()
        self.stdout.write(self.style.WARNING(f'Borradas {total_cam} camaras.'))

        # 2) Borrar PLANTAS con nombre numerico (basura del Excel mal cargado)
        plantas_basura = [p for p in Planta.objects.all() if str(p.nombre).strip().isdigit()]
        nombres_pb = [p.nombre for p in plantas_basura]
        for p in plantas_basura:
            p.delete()
        self.stdout.write(self.style.WARNING(f'Borradas {len(plantas_basura)} plantas basura: {nombres_pb}'))

        # 3) Borrar UBICACIONES con nombre numerico (las que salen en el desplegable: 70, 73, 78...)
        ubis_basura = [u for u in Ubicacion.objects.all() if str(u.nombre).strip().isdigit()]
        nombres_ub = [u.nombre for u in ubis_basura]
        for u in ubis_basura:
            u.delete()
        self.stdout.write(self.style.WARNING(f'Borradas {len(ubis_basura)} ubicaciones basura: {nombres_ub}'))

        # 4) Mostrar lo que queda (deben ser las 9 reales)
        quedan = list(Ubicacion.objects.values_list('nombre', flat=True))
        self.stdout.write(self.style.SUCCESS(f'LIMPIEZA OK. Camaras: {Camara.objects.count()} | '
                                             f'Plantas: {Planta.objects.count()} | '
                                             f'Ubicaciones que quedan ({len(quedan)}): {quedan}'))