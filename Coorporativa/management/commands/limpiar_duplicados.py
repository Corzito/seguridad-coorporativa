from django.core.management.base import BaseCommand
from Coorporativa.models import Camara
from django.db.models import Count

class Command(BaseCommand):
    help = 'Elimina camaras duplicadas dejando solo una por canal+planta'

    def handle(self, *args, **options):
        antes = Camara.objects.count()
        self.stdout.write(f'Camaras antes: {antes}')
        dups = Camara.objects.values('planta', 'canal').annotate(n=Count('id')).filter(n__gt=1)
        borradas = 0
        for d in dups:
            ids = list(Camara.objects.filter(planta=d['planta'], canal=d['canal']).order_by('id').values_list('id', flat=True))
            for cam_id in ids[1:]:
                Camara.objects.filter(id=cam_id).delete()
                borradas += 1
        despues = Camara.objects.count()
        self.stdout.write(f'Borradas: {borradas} | Camaras despues: {despues}')
