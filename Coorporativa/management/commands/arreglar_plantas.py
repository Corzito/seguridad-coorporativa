from django.core.management.base import BaseCommand
from Coorporativa.models import Planta, Ubicacion


class Command(BaseCommand):
    help = 'Borra ubicacion Tasco y plantas London DVR que esten vacias (sin camaras).'

    def handle(self, *args, **options):
        # 1) Borrar plantas llamadas "London DVR" que NO tengan camaras
        londons = Planta.objects.filter(nombre__iexact='London DVR')
        self.stdout.write(f'Encontradas {londons.count()} plantas "London DVR".')
        for p in londons:
            n = p.camaras.count()
            if n == 0:
                self.stdout.write(self.style.WARNING(f'  BORRANDO London DVR (id={p.id}) - tiene {n} camaras'))
                p.delete()
            else:
                self.stdout.write(self.style.SUCCESS(f'  CONSERVANDO London DVR (id={p.id}) - tiene {n} camaras'))

        # 2) Borrar la ubicacion Tasco (y lo que cuelgue de ella)
        tascos = Ubicacion.objects.filter(nombre__iexact='Tasco')
        for u in tascos:
            cam = sum(p.camaras.count() for p in u.plantas.all()) if hasattr(u, 'plantas') else 0
            self.stdout.write(self.style.WARNING(f'  BORRANDO ubicacion Tasco (id={u.id}) - {u.plantas.count() if hasattr(u, "plantas") else "?"} plantas, {cam} camaras'))
            u.delete()
        if not tascos:
            self.stdout.write('  No habia ubicacion Tasco.')

        # 3) Mostrar como queda
        ubis = list(Ubicacion.objects.values_list('nombre', flat=True))
        self.stdout.write(self.style.SUCCESS(f'LISTO. Ubicaciones ({len(ubis)}): {ubis}'))