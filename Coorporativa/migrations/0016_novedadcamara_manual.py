from django.db import migrations, models
import django.db.models.deletion


def migrar_relaciones_existentes(apps, schema_editor):
    """
    Copia las relaciones M2M actuales (novedad.camaras) a la nueva tabla NovedadCamara
    Esto preserva los datos de la novedad activa que ya existe.
    """
    Novedad = apps.get_model('Coorporativa', 'Novedad')
    NovedadCamara = apps.get_model('Coorporativa', 'NovedadCamara')

    for novedad in Novedad.objects.all():
        for camara in novedad.camaras.all():
            NovedadCamara.objects.get_or_create(
                novedad=novedad,
                camara=camara,
                defaults={
                    'hora_restablecimiento': novedad.hora_restablecimiento,
                }
            )


def reverse_migrar(apps, schema_editor):
    """Si hay que revertir, limpiamos la tabla intermedia"""
    NovedadCamara = apps.get_model('Coorporativa', 'NovedadCamara')
    NovedadCamara.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('Coorporativa', '0015_alter_camara_canal'),
    ]

    operations = [
        # PASO 1: Crear el modelo NovedadCamara (tabla intermedia)
        migrations.CreateModel(
            name='NovedadCamara',
            fields=[
                ('id', models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('hora_restablecimiento', models.TimeField(blank=True, help_text='Vacio = aun caida', null=True, verbose_name='Hora de restablecimiento de esta camara')),
                ('restablecida_por', models.CharField(blank=True, max_length=150, verbose_name='Restablecida por')),
                ('fecha_restablecimiento', models.DateTimeField(blank=True, null=True, verbose_name='Fecha y hora de marcado como restablecida')),
                ('camara', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='novedades_estado', to='Coorporativa.camara')),
                ('novedad', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='camaras_estado', to='Coorporativa.novedad')),
            ],
            options={
                'verbose_name': 'Camara en novedad',
                'verbose_name_plural': 'Camaras en novedades',
                'unique_together': {('novedad', 'camara')},
            },
        ),

        # PASO 2: Migrar relaciones existentes ANTES de tocar el campo camaras
        migrations.RunPython(migrar_relaciones_existentes, reverse_migrar),

        # PASO 3: Eliminar el campo M2M viejo
        migrations.RemoveField(
            model_name='novedad',
            name='camaras',
        ),

        # PASO 4: Recrear el campo camaras con through=NovedadCamara
        migrations.AddField(
            model_name='novedad',
            name='camaras',
            field=models.ManyToManyField(
                blank=True,
                help_text='Una o varias camaras afectadas por esta novedad',
                related_name='novedades',
                through='Coorporativa.NovedadCamara',
                to='Coorporativa.camara',
                verbose_name='Camaras afectadas',
            ),
        ),
    ]