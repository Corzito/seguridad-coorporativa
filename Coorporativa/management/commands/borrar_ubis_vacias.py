from django.core.management.base import BaseCommand
from Coorporativa.models import Ubicacion, Planta, Camara


class Command(BaseCommand):
    help = 'Borra ubicaciones vacias (sin plantas). NO toca camaras ni plantas con datos.'

    def handle(self, *args, **options):
        self.stdout.write("=" * 60)
        self.stdout.write("ANTES:")
        self.stdout.write("=" * 60)
        for u in Ubicacion.objects.all().order_by('id'):
            p = u.plantas.count()
            c = sum(pl.camaras.count() for pl in u.plantas.all())
            self.stdout.write(f"  ID={u.id} | '{u.nombre}' | plantas={p} | camaras={c}")

        # Borrar ubicaciones SIN plantas
        vacias = [u for u in Ubicacion.objects.all() if u.plantas.count() == 0]
        self.stdout.write(f"\nUbicaciones vacias a borrar: {len(vacias)}")
        for u in vacias:
            self.stdout.write(f"  BORRANDO id={u.id} '{u.nombre}'")
            u.delete()

        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("DESPUES:")
        self.stdout.write("=" * 60)
        for u in Ubicacion.objects.all().order_by('nombre'):
            p = u.plantas.count()
            c = sum(pl.camaras.count() for pl in u.plantas.all())
            self.stdout.write(f"  '{u.nombre}' | plantas={p} | camaras={c}")

        self.stdout.write(self.style.SUCCESS(
            f"\nTotal camaras: {Camara.objects.count()} (debe seguir igual)"
        ))