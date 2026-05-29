from django.core.management.base import BaseCommand
from Coorporativa.models import Planta, Camara


class Command(BaseCommand):
    help = 'Borra plantas que no tienen ninguna camara. NO toca plantas con datos.'

    def handle(self, *args, **options):
        self.stdout.write("=" * 60)
        self.stdout.write("PLANTAS VACIAS A BORRAR:")
        self.stdout.write("=" * 60)

        vacias = [p for p in Planta.objects.all() if p.camaras.count() == 0]
        self.stdout.write(f"Encontradas {len(vacias)} plantas sin camaras:\n")

        for p in vacias:
            ubi = p.ubicacion.nombre if p.ubicacion else 'SIN UBI'
            self.stdout.write(f"  BORRANDO: [{ubi}] '{p.nombre}' (id={p.id})")
            p.delete()

        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("RESULTADO:")
        self.stdout.write("=" * 60)
        self.stdout.write(self.style.SUCCESS(
            f"Total plantas restantes: {Planta.objects.count()} | "
            f"Total camaras: {Camara.objects.count()} (debe seguir igual)"
        ))