"""
Comando: python manage.py cargar_camaras

Lee el archivo datos_iniciales/camaras.xlsx y crea automaticamente
las Ubicaciones, Plantas y Camaras en la base de datos.
"""
import re
import pandas as pd
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from Coorporativa.models import Ubicacion, Planta, Camara


# Mapeo de descripciones del Excel a los AREA_CHOICES del modelo Planta
MAPEO_AREAS = {
    'parqueadero': 'PARQUEADERO',
    'oficinas': 'OFICINAS',
    'hornos': 'HORNOS',
    'acopio': 'ACOPIO',
    'mina': 'MINA',
    'planta': 'PLANTA',
    'ingreso': 'INGRESO',
    'porteria': 'INGRESO',
    'bascula': 'BASCULA',
    'almacen': 'ALMACEN',
    'maquila': 'MAQUILA',
    'puertos': 'PUERTOS',
    'proyecto': 'PROYECTO',
}


def detectar_area(descripcion):
    """Convierte la descripcion del Excel a un AREA_CHOICES valido"""
    if not descripcion or pd.isna(descripcion):
        return 'OTRO'
    desc = str(descripcion).strip().lower()
    for clave, valor in MAPEO_AREAS.items():
        if clave in desc:
            return valor
    return 'OTRO'


def detectar_tipo_camara(nombre):
    """Detecta el tipo de camara segun palabras clave en el nombre"""
    if not nombre:
        return 'FIJA'
    n = nombre.upper()
    if 'PTZ' in n:
        return 'PTZ'
    if 'DOMO' in n or n.startswith('D') and re.match(r'^D\d', n):
        return 'DOMO'
    if 'IP' in n.split():
        return 'IP'
    return 'FIJA'


def parsear_canales(texto_canales):
    """
    Toma la celda 'CANAL Y UBICACION CAMARAS' del Excel y la separa
    en una lista de (canal, nombre) para cada camara.

    Ejemplo de entrada:
        "CANAL 1: PTZ MILPA 4 1\nCANAL 2: INGRESO MILPA 4\nD1: BASCULA"

    Salida:
        [('CANAL 1', 'PTZ MILPA 4 1'), ('CANAL 2', 'INGRESO MILPA 4'), ('D1', 'BASCULA')]
    """
    if not texto_canales or pd.isna(texto_canales):
        return []

    texto = str(texto_canales).strip()
    # Reemplazar saltos de linea y multiples espacios
    texto = re.sub(r'\r\n|\r|\n', '\n', texto)
    lineas = [l.strip() for l in texto.split('\n') if l.strip()]

    resultado = []
    canal_auto = 0  # Contador para lineas sin canal explicito

    for linea in lineas:
        # Patron: "CANAL N:" o "CANAL N " o "Dn:" o "Dn "
        match = re.match(r'^(CANAL\s*\d+|D\d+)\s*[:\-]?\s*(.+)$', linea, re.IGNORECASE)
        if match:
            canal = match.group(1).upper().strip()
            canal = re.sub(r'\s+', ' ', canal)
            nombre = match.group(2).strip()
            # Limpiar numeros sueltos al final tipo "PTZ 1   1"
            nombre = re.sub(r'\s+\d+\s*$', '', nombre).strip()
            if nombre:
                resultado.append((canal, nombre))
        else:
            # Linea sin canal explicito, asignamos uno
            canal_auto += 1
            nombre = re.sub(r'\s+\d+\s*$', '', linea).strip()
            if nombre:
                resultado.append((f"S/N {canal_auto}", nombre))

    return resultado


class Command(BaseCommand):
    help = 'Carga las ubicaciones, plantas y camaras desde datos_iniciales/camaras.xlsx'

    def add_arguments(self, parser):
        parser.add_argument(
            '--limpiar',
            action='store_true',
            help='Borra todas las camaras, plantas y ubicaciones antes de cargar',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        ruta_excel = Path('datos_iniciales') / 'camaras.xlsx'

        if not ruta_excel.exists():
            self.stdout.write(self.style.ERROR(
                f"No se encontro el archivo: {ruta_excel}"
            ))
            return

        if options['limpiar']:
            self.stdout.write(self.style.WARNING("Borrando datos existentes..."))
            Camara.objects.all().delete()
            Planta.objects.all().delete()
            Ubicacion.objects.all().delete()
            self.stdout.write(self.style.SUCCESS("Datos anteriores eliminados."))

        self.stdout.write(f"Leyendo {ruta_excel}...")

        try:
            df = pd.read_excel(ruta_excel, sheet_name='TOTAL')
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error leyendo Excel: {e}"))
            return

        # Renombrar columnas
        df = df.rename(columns={
            'Ubicación': 'ubicacion',
            'Descripción': 'descripcion',
            'Nombre Planta ': 'planta',
            'CAM TOTAL': 'cam_total',
            'CANAL Y UBICACIÓN CAMARAS': 'canales',
        })

        # Forward-fill ubicacion y descripcion (las celdas vacias toman el valor anterior)
        df['ubicacion'] = df['ubicacion'].ffill()
        df['descripcion'] = df['descripcion'].ffill()

        # Filtrar filas que tengan planta o canales
        df = df[df['planta'].notna() | df['canales'].notna()]

        total_ubicaciones = 0
        total_plantas = 0
        total_camaras = 0
        plantas_sin_canales = 0

        for _, fila in df.iterrows():
            nombre_ubicacion = str(fila['ubicacion']).strip().title() if pd.notna(fila['ubicacion']) else None
            nombre_planta = str(fila['planta']).strip() if pd.notna(fila['planta']) else None
            descripcion = fila['descripcion']
            texto_canales = fila['canales']

            if not nombre_ubicacion or not nombre_planta:
                continue

            # Crear/obtener Ubicacion
            ubicacion, creada_ub = Ubicacion.objects.get_or_create(
                nombre=nombre_ubicacion,
                defaults={'descripcion': ''}
            )
            if creada_ub:
                total_ubicaciones += 1
                self.stdout.write(self.style.SUCCESS(f"  + Ubicacion creada: {ubicacion.nombre}"))

            # Crear/obtener Planta
            area = detectar_area(descripcion)
            planta, creada_pl = Planta.objects.get_or_create(
                ubicacion=ubicacion,
                nombre=nombre_planta,
                defaults={'area': area}
            )
            if creada_pl:
                total_plantas += 1

            # Parsear y crear Camaras
            canales = parsear_canales(texto_canales)

            if not canales:
                plantas_sin_canales += 1
                continue

            for canal, nombre_camara in canales:
                tipo = detectar_tipo_camara(nombre_camara)
                # Evitar duplicados
                if not Camara.objects.filter(planta=planta, canal=canal, nombre=nombre_camara).exists():
                    Camara.objects.create(
                        planta=planta,
                        canal=canal,
                        nombre=nombre_camara,
                        tipo=tipo,
                    )
                    total_camaras += 1

        # Resumen final
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=" * 60))
        self.stdout.write(self.style.SUCCESS("CARGA COMPLETA"))
        self.stdout.write(self.style.SUCCESS("=" * 60))
        self.stdout.write(f"  Ubicaciones creadas: {total_ubicaciones}")
        self.stdout.write(f"  Plantas creadas: {total_plantas}")
        self.stdout.write(f"  Camaras creadas: {total_camaras}")
        if plantas_sin_canales:
            self.stdout.write(self.style.WARNING(
                f"  Plantas sin detalle de canales: {plantas_sin_canales}"
            ))
        self.stdout.write("")
        self.stdout.write(f"  TOTAL en BD:")
        self.stdout.write(f"    Ubicaciones: {Ubicacion.objects.count()}")
        self.stdout.write(f"    Plantas: {Planta.objects.count()}")
        self.stdout.write(f"    Camaras: {Camara.objects.count()}")