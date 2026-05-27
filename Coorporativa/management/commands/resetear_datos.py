from django.core.management.base import BaseCommand
from Coorporativa.models import Novedad, RegistroAuditoria, Mantenimiento


class Command(BaseCommand):
    help = 'Borra novedades, bitacora y mantenimientos. CONSERVA camaras, plantas y ubicaciones.'

    def handle(self, *args, **options):
        # Novedades (reportes) - tambien borra observaciones del historial en cascada
        n = Novedad.objects.count()
        Novedad.objects.all().delete()
        self.stdout.write(self.style.WARNING(f'Borradas {n} novedades/reportes.'))

        # Bitacora / auditoria
        a = RegistroAuditoria.objects.count()
        RegistroAuditoria.objects.all().delete()
        self.stdout.write(self.style.WARNING(f'Borrados {a} registros de bitacora.'))

        # Mantenimientos
        m = Mantenimiento.objects.count()
        Mantenimiento.objects.all().delete()
        self.stdout.write(self.style.WARNING(f'Borrados {m} mantenimientos.'))

        # Confirmar que las camaras siguen intactas
        from Coorporativa.models import Camara, Planta, Ubicacion
        self.stdout.write(self.style.SUCCESS(
            f'LISTO. Se conservan: {Camara.objects.count()} camaras, '
            f'{Planta.objects.count()} plantas, {Ubicacion.objects.count()} ubicaciones.'
        ))