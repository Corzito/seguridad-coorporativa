from django.core.management.base import BaseCommand
from Coorporativa.models import Camara

class Command(BaseCommand):
    help = 'Borra TODAS las camaras'

    def handle(self, *args, **options):
        total = Camara.objects.count()
        Camara.objects.all().delete()
        self.stdout.write(f'Borradas {total} camaras. Ahora hay {Camara.objects.count()}.')
