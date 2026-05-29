#!/usr/bin/env bash
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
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
python manage.py borrar_plantas_vacias