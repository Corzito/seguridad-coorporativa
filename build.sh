#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

# Crear superusuario si no existe
python manage.py shell -c "
from django.contrib.auth.models import User;
from Coorporativa.models import PerfilUsuario;
if not User.objects.filter(username='corzo').exists():
    user = User.objects.create_superuser('corzo', 'duvanporras561@gmail.com', 'Corzo20061411*');
    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=user, defaults={'rol': 'ADMIN'});
    print('Superusuario corzo creado');
else:
    print('Superusuario ya existe');
"

# Cargar camaras desde Excel si la BD esta vacia
python manage.py shell -c "
from Coorporativa.models import Camara;
total = Camara.objects.count();
print(f'Camaras actuales en BD: {total}');
if total == 0:
    from django.core.management import call_command;
    print('BD vacia, cargando camaras desde Excel...');
    call_command('cargar_camaras');
else:
    print('Camaras ya cargadas, no se hace nada');
"

# Limpiar camaras duplicadas (TEMPORAL - quitar despues de este deploy)
python manage.py limpiar_duplicados