from django.core.management.base import BaseCommand
from Coorporativa.models import Ubicacion, Planta, Camara


def normalizar(nombre):
    """Quita tildes y pasa a minusculas para comparar."""
    s = str(nombre).strip().lower()
    for k, v in {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n"}.items():
        s = s.replace(k, v)
    return s


class Command(BaseCommand):
    help = 'Arregla ubicaciones duplicadas: mueve plantas de la vieja a la nueva, borra vacias. NO toca camaras.'

    def handle(self, *args, **options):
        self.stdout.write("=" * 60)
        self.stdout.write("ESTADO ACTUAL DE RENDER:")
        self.stdout.write("=" * 60)
        for u in Ubicacion.objects.all().order_by('id'):
            p = u.plantas.count()
            c = sum(pl.camaras.count() for pl in u.plantas.all())
            self.stdout.write(f"  ID={u.id} | nombre='{u.nombre}' | plantas={p} | camaras={c}")

        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("AGRUPANDO POR NOMBRE NORMALIZADO (sin tildes):")
        self.stdout.write("=" * 60)

        # Agrupar ubicaciones por nombre normalizado
        grupos = {}
        for u in Ubicacion.objects.all():
            key = normalizar(u.nombre)
            grupos.setdefault(key, []).append(u)

        for key, ubis in grupos.items():
            if len(ubis) < 2:
                continue  # no es duplicado
            self.stdout.write(f"\nDUPLICADO encontrado: '{key}'")
            # Elegir la "maestra": la que tenga el nombre CON tildes (mas largo en bytes utf-8) o la que tenga plantas
            con_plantas = [u for u in ubis if u.plantas.count() > 0]
            sin_plantas = [u for u in ubis if u.plantas.count() == 0]

            if not con_plantas:
                # ninguna tiene plantas, dejar la primera y borrar el resto
                maestra = ubis[0]
                resto = ubis[1:]
            elif not sin_plantas:
                # todas tienen plantas, no tocar (raro)
                self.stdout.write(self.style.WARNING(f"  Todas tienen plantas, NO se toca. Revisa manual."))
                continue
            else:
                # Hay una con tilde vacia y otra sin tilde con plantas
                # Maestra = la que tenga tildes (la nueva, la que se ve en el desplegable)
                maestra = max(ubis, key=lambda u: sum(1 for c in u.nombre if c in 'áéíóúÁÉÍÓÚñÑ'))
                # Si la maestra no tiene plantas, mover las plantas de las otras
                resto = [u for u in ubis if u.id != maestra.id]

            self.stdout.write(f"  MAESTRA: id={maestra.id} '{maestra.nombre}' ({maestra.plantas.count()} plantas)")
            for u in resto:
                n_plantas = u.plantas.count()
                if n_plantas > 0:
                    self.stdout.write(f"  Moviendo {n_plantas} plantas de id={u.id} '{u.nombre}' -> maestra")
                    u.plantas.update(ubicacion=maestra)
                self.stdout.write(f"  Borrando ubicacion vacia id={u.id} '{u.nombre}'")
                u.delete()

        self.stdout.write("\n" + "=" * 60)
        self.stdout.write("ESTADO FINAL:")
        self.stdout.write("=" * 60)
        total_cam = Camara.objects.count()
        for u in Ubicacion.objects.all().order_by('nombre'):
            p = u.plantas.count()
            c = sum(pl.camaras.count() for pl in u.plantas.all())
            self.stdout.write(f"  '{u.nombre}' | plantas={p} | camaras={c}")
        self.stdout.write(self.style.SUCCESS(f"\nTOTAL camaras: {total_cam} (debe ser el mismo de antes)"))