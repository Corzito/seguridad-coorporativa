from django.db import models
from django.utils import timezone
from datetime import datetime, timedelta


# ============================================================
# UBICACION (Ciudades/Municipios)
# ============================================================
class Ubicacion(models.Model):
    nombre = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Ubicacion"
    )
    descripcion = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Descripcion"
    )
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Ubicacion"
        verbose_name_plural = "Ubicaciones"
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


# ============================================================
# PLANTA (Sedes dentro de una ubicacion)
# ============================================================
class Planta(models.Model):
    AREA_CHOICES = [
        ('PARQUEADERO', 'Parqueadero'),
        ('OFICINAS', 'Oficinas'),
        ('HORNOS', 'Hornos'),
        ('ACOPIO', 'Acopio'),
        ('MINA', 'Mina'),
        ('PLANTA', 'Planta'),
        ('INGRESO', 'Ingreso/Porteria'),
        ('BASCULA', 'Bascula'),
        ('ALMACEN', 'Almacen'),
        ('MAQUILA', 'Maquila'),
        ('PUERTOS', 'Puertos'),
        ('PROYECTO', 'Proyecto'),
        ('OTRO', 'Otro'),
    ]

    ubicacion = models.ForeignKey(
        Ubicacion,
        on_delete=models.CASCADE,
        related_name='plantas',
        verbose_name="Ubicacion"
    )
    nombre = models.CharField(max_length=200, verbose_name="Nombre Planta")
    area = models.CharField(
        max_length=20,
        choices=AREA_CHOICES,
        default='OTRO',
        verbose_name="Area / Descripcion"
    )
    activo = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Planta"
        verbose_name_plural = "Plantas"
        ordering = ['ubicacion__nombre', 'nombre']
        unique_together = ['ubicacion', 'nombre']

    def __str__(self):
        return f"{self.nombre} ({self.ubicacion.nombre})"

    @property
    def total_camaras(self):
        return self.camaras.filter(activo=True).count()


# ============================================================
# CAMARA (Cada camara con su canal y nombre)
# ============================================================
class Camara(models.Model):
    TIPO_CHOICES = [
        ('PTZ', 'PTZ'),
        ('FIJA', 'Fija'),
        ('DOMO', 'Domo'),
        ('IP', 'IP'),
        ('OTRO', 'Otro'),
    ]
    planta = models.ForeignKey(
        Planta,
        on_delete=models.CASCADE,
        related_name='camaras',
        verbose_name="Planta"
    )
    canal = models.TextField(
        blank=True,
        null=True,
        default="",
        verbose_name="Canal",
        help_text="Ej: CANAL 1, D1, D2, etc. (opcional)"
    )
    
    
    nombre = models.TextField(
        verbose_name="Nombre / Ubicacion fisica",
        help_text="Ej: PTZ MILPA 4, INGRESO PRINCIPAL, etc."
    )
    tipo = models.CharField(
        max_length=10,
        choices=TIPO_CHOICES,
        default='FIJA',
        verbose_name="Tipo de camara"
    )
    activo = models.BooleanField(
        default=True,
        verbose_name="Operativa"
    )
    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones"
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Camara"
        verbose_name_plural = "Camaras"
        ordering = ['planta__ubicacion__nombre', 'planta__nombre', 'id']

    def __str__(self):
        return f"{self.canal}: {self.nombre} - {self.planta.nombre}"

    @property
    def fuera_de_servicio(self):
        """Indica si la camara esta en alguna novedad activa (sin restablecer)"""
        return self.novedades.filter(hora_restablecimiento__isnull=True).exists()


# ============================================================
# NOVEDAD (Reporte de falla - puede afectar VARIAS camaras)
# ============================================================
class Novedad(models.Model):
    CATEGORIA_CHOICES = [
        ('ENERGIA', 'Energia Electrica'),
        ('INTERNET', 'Internet'),
        ('SISTEMAS', 'Sistemas Instalados'),
    ]

    SUBCATEGORIA_CHOICES = [
        # ENERGIA
        ('ENERGIA_APAGON', 'Apagon / Corte de energia'),
        ('ENERGIA_EBSA_ENEL', 'Falla por mantenimiento de empresa de energia (EBSA/ENEL)'),
        ('ENERGIA_COMPANIA', 'Falla por mantenimiento de personal de la compania'),
        ('ENERGIA_CLIMA', 'Factor climatico'),
        ('ENERGIA_DESCONOCIDO', 'Factor desconocido'),
        # INTERNET
        ('INTERNET_CONTRATISTA', 'Falla por mantenimiento o novedad con el contratista'),
        ('INTERNET_TERCEROS', 'Falla por danos ocasionados por terceros'),
        ('INTERNET_CLIMA', 'Equipos que presentan dano por factor climatico'),
        ('INTERNET_DESCONOCIDO', 'Factor desconocido'),
        # SISTEMAS
        ('SISTEMAS_MTTO_HW', 'Mantenimiento preventivo/correctivo de hardware - firmware'),
        ('SISTEMAS_SOBRETENSION', 'Bloqueo de equipos por sobre tension'),
        ('SISTEMAS_TERCEROS', 'Falla por danos ocasionados por terceros'),
        ('SISTEMAS_TIEMPO_USO', 'Equipos que presentan dano por tiempo de uso o requieren mantenimiento'),
    ]

    # ===== Localizacion =====
    planta = models.ForeignKey(
        Planta,
        on_delete=models.CASCADE,
        related_name='novedades',
        verbose_name="Planta / Mina / Maquila",
        null=True,
        blank=True,
        help_text="Planta principal donde ocurrio la novedad"
    )
    camaras = models.ManyToManyField(
        Camara,
        related_name='novedades',
        verbose_name="Camaras afectadas",
        blank=True,
        through='NovedadCamara',
        help_text="Una o varias camaras afectadas por esta novedad"
    )

   # ===== Clasificacion =====
    categoria = models.CharField(
        max_length=20,
        choices=CATEGORIA_CHOICES,
        blank=True,
        default='',
        verbose_name="Categoria de falla"
    )
    subcategoria = models.CharField(
        max_length=30,
        choices=SUBCATEGORIA_CHOICES,
        blank=True,
        default='',
        verbose_name="Subcategoria"
    )
    # ===== Tiempos =====
    fecha = models.DateField(
        default=timezone.now,
        verbose_name="Dia"
    )
    hora_falla = models.TimeField(verbose_name="Hora de la falla")
    hora_restablecimiento = models.TimeField(
        blank=True,
        null=True,
        verbose_name="Hora de restablecimiento",
        help_text="Dejar vacio si la falla sigue activa"
    )
    duracion = models.DurationField(
        blank=True,
        null=True,
        verbose_name="Tiempo de duracion",
        help_text="Se calcula automaticamente"
    )

    # ===== Detalles =====
    observaciones = models.TextField(
        blank=True,
        verbose_name="Observaciones"
    )
    acciones_realizadas = models.TextField(
        blank=True,
        null=True,
        verbose_name="Acciones realizadas / Solucion aplicada",
        help_text="Describe que se hizo para resolver la novedad"
    )

    # ===== Aprobacion (para novedades creadas por operadores) =====
    ESTADO_APROBACION_CHOICES = [
        ('APROBADA', 'Aprobada'),
        ('PENDIENTE', 'Pendiente de aprobacion'),
        ('RECHAZADA', 'Rechazada'),
    ]
    estado_aprobacion = models.CharField(
        max_length=12,
        choices=ESTADO_APROBACION_CHOICES,
        default='APROBADA',
        verbose_name="Estado de aprobacion"
    )
    creado_por_rol = models.CharField(max_length=20, blank=True, verbose_name="Rol de quien creo")
    es_segundo_fallo = models.BooleanField(default=False, verbose_name="Es segundo fallo (aviso)")
    aviso_visto = models.BooleanField(default=False, verbose_name="Admin ya vio el aviso")
    reportado_por = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Reportado por (supervisor)"
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Novedad"
        verbose_name_plural = "Novedades"
        ordering = ['-fecha', '-hora_falla']

    def __str__(self):
        planta_str = self.planta.nombre if self.planta else "Sin planta"
        return f"{self.fecha} - {planta_str} - {self.get_categoria_display()}"

    def save(self, *args, **kwargs):
        """Calcula automaticamente la duracion antes de guardar"""
        if self.hora_falla and self.hora_restablecimiento:
            dt_falla = datetime.combine(self.fecha, self.hora_falla)
            dt_rest = datetime.combine(self.fecha, self.hora_restablecimiento)

            # Si la hora de restablecimiento es menor, asumimos que cruzo medianoche
            if dt_rest < dt_falla:
                dt_rest += timedelta(days=1)

            self.duracion = dt_rest - dt_falla
        else:
            self.duracion = None
        super().save(*args, **kwargs)

    @property
    def esta_activa(self):
        """True si la novedad aun no tiene hora de restablecimiento"""
        return self.hora_restablecimiento is None

    @property
    def total_camaras_afectadas(self):
        """Cuenta cuantas camaras estan asociadas a esta novedad"""
        return self.camaras.count()

    @property
    def duracion_formateada(self):
        """Devuelve la duracion en formato HH:MM:SS"""
        if not self.duracion:
            return "En curso"
        total_segundos = int(self.duracion.total_seconds())
        horas = total_segundos // 3600
        minutos = (total_segundos % 3600) // 60
        segundos = total_segundos % 60
        return f"{horas:02d}:{minutos:02d}:{segundos:02d}"

    @property
    def ubicacion(self):
        """Atajo para obtener la ubicacion via la planta"""
        return self.planta.ubicacion if self.planta else None
    
    # ============================================================
# PERFIL DE USUARIO (ROLES)
# ============================================================
class PerfilUsuario(models.Model):
    """Perfil extendido del usuario con su rol en el sistema."""

    ROL_CHOICES = [
        ('ADMIN', 'Administrador'),
        ('OPERADOR', 'Operador'),
        ('CONSULTOR', 'Consultor'),
    ]

    usuario = models.OneToOneField(
        'auth.User',
        on_delete=models.CASCADE,
        related_name='perfil'
    )
    rol = models.CharField(
        max_length=20,
        choices=ROL_CHOICES,
        default='OPERADOR',
        verbose_name="Rol del usuario"
    )
    cargo = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Cargo",
        help_text="Ej: Supervisor de seguridad, Operador CCTV, etc."
    )
    telefono = models.CharField(max_length=20, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Perfil de Usuario"
        verbose_name_plural = "Perfiles de Usuarios"

    def __str__(self):
        return f"{self.usuario.username} ({self.get_rol_display()})"

    @property
    def es_admin(self):
        return self.rol == 'ADMIN'

    @property
    def es_operador(self):
        return self.rol == 'OPERADOR'

    @property
    def es_consultor(self):
        return self.rol == 'CONSULTOR'

    @property
    def puede_ver_admin(self):
        """Admin y Consultor pueden ver el panel admin."""
        return self.rol in ('ADMIN', 'CONSULTOR')

    @property
    def solo_lectura(self):
        """El consultor no puede crear ni editar nada."""
        return self.rol == 'CONSULTOR'
    
# Signal: crear perfil automáticamente al crear un usuario
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User

@receiver(post_save, sender=User)
def crear_perfil_usuario(sender, instance, created, **kwargs):
    if created:
        # Si es superuser → ADMIN, si no → OPERADOR
        rol = 'ADMIN' if instance.is_superuser else 'OPERADOR'
        PerfilUsuario.objects.create(usuario=instance, rol=rol)

        # ============================================================
# REGISTRO DE AUDITORIA (Bitacora de movimientos)
# ============================================================
class RegistroAuditoria(models.Model):
    ACCION_CHOICES = [
        ('LOGIN', 'Inicio de sesion'),
        ('LOGOUT', 'Cierre de sesion'),
        ('CREAR_NOVEDAD', 'Creo novedad'),
        ('RESOLVER_NOVEDAD', 'Resolvio novedad'),
        ('REABRIR_NOVEDAD', 'Reabrio novedad'),
        ('GUARDAR_ACCIONES', 'Guardo acciones'),
        ('CREAR_USUARIO', 'Creo usuario'),
        ('EDITAR_USUARIO', 'Edito usuario'),
        ('ELIMINAR_USUARIO', 'Elimino usuario'),
        ('OTRO', 'Otro'),
    ]

    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='registros')
    username_texto = models.CharField(max_length=150, blank=True)  # backup por si se borra el user
    accion = models.CharField(max_length=30, choices=ACCION_CHOICES, default='OTRO')
    detalle = models.CharField(max_length=255, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    fecha_hora = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-fecha_hora']
        verbose_name = 'Registro de auditoria'
        verbose_name_plural = 'Registros de auditoria'

    def __str__(self):
        return f"{self.username_texto} - {self.get_accion_display()} - {self.fecha_hora}"
    
    # ============================================================
# MANTENIMIENTO PROGRAMADO
# ============================================================
class Mantenimiento(models.Model):
    ALCANCE_CHOICES = [
        ('CAMARA', 'Camara individual'),
        ('PLANTA', 'Por planta / sede'),
        ('UBICACION', 'Por ubicacion / zona'),
        ('GENERAL', 'General (todo el sistema)'),
    ]

    ESTADO_CHOICES = [
        ('PROGRAMADO', 'Programado'),
        ('COMPLETADO', 'Completado'),
        ('CANCELADO', 'Cancelado'),
    ]

    alcance = models.CharField(
        max_length=15,
        choices=ALCANCE_CHOICES,
        default='PLANTA',
        verbose_name="Alcance del mantenimiento"
    )
    # Segun el alcance, se llena uno de estos (o ninguno si es GENERAL)
    camara = models.ForeignKey(
        Camara, on_delete=models.CASCADE, null=True, blank=True,
        related_name='mantenimientos', verbose_name="Camara"
    )
    planta = models.ForeignKey(
        Planta, on_delete=models.CASCADE, null=True, blank=True,
        related_name='mantenimientos', verbose_name="Planta"
    )
    ubicacion = models.ForeignKey(
        Ubicacion, on_delete=models.CASCADE, null=True, blank=True,
        related_name='mantenimientos', verbose_name="Ubicacion"
    )

    fecha_mantenimiento = models.DateField(verbose_name="Fecha del mantenimiento")
    dias_aviso = models.PositiveIntegerField(
        default=7,
        verbose_name="Dias de anticipacion del aviso"
    )
    descripcion = models.TextField(blank=True, verbose_name="Descripcion / Notas")
    estado = models.CharField(
        max_length=15, choices=ESTADO_CHOICES, default='PROGRAMADO'
    )

    creado_por = models.CharField(max_length=150, blank=True)
    fecha_completado = models.DateField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Mantenimiento"
        verbose_name_plural = "Mantenimientos"
        ordering = ['fecha_mantenimiento']

    def __str__(self):
        return f"{self.get_alcance_display()} - {self.fecha_mantenimiento}"

    @property
    def objetivo_texto(self):
        """Texto legible de a quien aplica el mantenimiento."""
        if self.alcance == 'CAMARA' and self.camara:
            return f"{self.camara.canal} - {self.camara.nombre}"
        elif self.alcance == 'PLANTA' and self.planta:
            return f"{self.planta.nombre} ({self.planta.ubicacion.nombre})"
        elif self.alcance == 'UBICACION' and self.ubicacion:
            return self.ubicacion.nombre
        elif self.alcance == 'GENERAL':
            return "Todo el sistema"
        return "—"

    @property
    def dias_restantes(self):
        """Cuantos dias faltan para el mantenimiento (negativo si ya paso)."""
        return (self.fecha_mantenimiento - timezone.localdate()).days

    @property
    def esta_proximo(self):
        """True si esta dentro del periodo de aviso y aun no se hizo."""
        if self.estado != 'PROGRAMADO':
            return False
        return 0 <= self.dias_restantes <= self.dias_aviso

    @property
    def esta_vencido(self):
        """True si ya paso la fecha y sigue programado."""
        return self.estado == 'PROGRAMADO' and self.dias_restantes < 0


    # ============================================================
# OBSERVACION DE NOVEDAD (historial - no se borran)
# ============================================================
class ObservacionNovedad(models.Model):
    novedad = models.ForeignKey(
        'Novedad',
        on_delete=models.CASCADE,
        related_name='observaciones_historial',
        verbose_name="Novedad"
    )
    texto = models.TextField(verbose_name="Observacion")
    autor = models.CharField(max_length=150, blank=True, verbose_name="Agregada por")
    fecha_hora = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Observacion de novedad"
        verbose_name_plural = "Observaciones de novedad"
        ordering = ['fecha_hora']

    def __str__(self):
        return f"Obs #{self.id} - Novedad #{self.novedad_id}"
    
    # ============================================================
# RELACION NOVEDAD <-> CAMARA con estado individual
# ============================================================
class NovedadCamara(models.Model):
    novedad = models.ForeignKey(
        'Novedad',
        on_delete=models.CASCADE,
        related_name='camaras_estado'
    )
    camara = models.ForeignKey(
        'Camara',
        on_delete=models.CASCADE,
        related_name='novedades_estado'
    )
    hora_restablecimiento = models.TimeField(
        blank=True,
        null=True,
        verbose_name="Hora de restablecimiento de esta camara",
        help_text="Vacio = aun caida"
    )
    restablecida_por = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Restablecida por"
    )
    fecha_restablecimiento = models.DateTimeField(
        blank=True,
        null=True,
        verbose_name="Fecha y hora de marcado como restablecida"
    )

    class Meta:
        verbose_name = "Camara en novedad"
        verbose_name_plural = "Camaras en novedades"
        unique_together = ['novedad', 'camara']

    def __str__(self):
        estado = "Restablecida" if self.hora_restablecimiento else "Caida"
        return f"Novedad #{self.novedad_id} - Camara #{self.camara_id} ({estado})"
    
    # ============================================================
# REGISTRO DE GRABACION DE CAMARAS
# ============================================================

class RegistroGrabacion(models.Model):
    """Seguimiento del tiempo de grabacion de cada camara (90 dias)."""
    DIAS_TOTALES = 90  # dias que debe grabar cada camara
    
    camara = models.ForeignKey(
        'Camara',
        on_delete=models.CASCADE,
        related_name='registros_grabacion',
        verbose_name='Camara'
    )
    fecha_inicio = models.DateField(
        verbose_name='Fecha de inicio de grabacion'
    )
    fecha_cierre = models.DateField(
        null=True,
        blank=True,
        verbose_name='Fecha de cierre (opcional)'
    )
    observaciones = models.TextField(
        blank=True,
        default='',
        verbose_name='Observaciones'
    )
    usuario_registro = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name='registros_grabacion_creados',
        verbose_name='Usuario que registro'
    )
    fecha_creacion = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Fecha del registro'
    )
    activo = models.BooleanField(
        default=True,
        verbose_name='Registro activo'
    )
    
    class Meta:
        verbose_name = 'Registro de grabacion'
        verbose_name_plural = 'Registros de grabacion'
        ordering = ['-fecha_creacion']
    
    def __str__(self):
        return f"{self.camara} - Inicio {self.fecha_inicio}"
    
    @property
    def dias_grabados(self):
        """Calcula cuantos dias lleva grabando desde fecha_inicio."""
        from datetime import date
        fecha_fin = self.fecha_cierre or date.today()
        delta = (fecha_fin - self.fecha_inicio).days
        return max(0, delta)
    
    @property
    def dias_restantes(self):
        """Dias que faltan para completar los 90 dias."""
        return max(0, self.DIAS_TOTALES - self.dias_grabados)
    
    @property
    def porcentaje_avance(self):
        """Porcentaje de avance (0-100)."""
        if self.DIAS_TOTALES == 0:
            return 100
        pct = (self.dias_grabados / self.DIAS_TOTALES) * 100
        return min(100, round(pct, 1))
    
    @property
    def estado_visual(self):
        """Retorna el estado visual: 'ok', 'por_vencer', 'vencido', 'cerrado'."""
        if not self.activo:
            return 'cerrado'
        restantes = self.dias_restantes
        if restantes == 0:
            return 'vencido'
        if restantes <= 10:
            return 'por_vencer'
        return 'ok'