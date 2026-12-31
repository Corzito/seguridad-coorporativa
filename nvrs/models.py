from django.db import models
from django.utils import timezone


class NVRDevice(models.Model):

    PROTOCOL_CHOICES = [
        ('http', 'HTTP'),
        ('https', 'HTTPS'),
    ]

    STATUS_CHOICES = [
        ('online', 'En línea'),
        ('offline', 'Sin conexión'),
        ('error', 'Error'),
    ]

    nombre = models.CharField(max_length=150, verbose_name="Nombre del NVR")
    ubicacion = models.CharField(max_length=150, blank=True, verbose_name="Ubicación / Sede")
    protocolo = models.CharField(max_length=10, choices=PROTOCOL_CHOICES, default='http')
    host = models.CharField(max_length=120, verbose_name="IP o dominio")
    port = models.PositiveIntegerField(default=80, verbose_name="Puerto HTTP/HTTPS")
    username = models.CharField(max_length=100, default='admin', verbose_name="Usuario")
    password = models.CharField(max_length=512, blank=True, verbose_name="Contraseña (cifrada)")
    activo = models.BooleanField(default=True, verbose_name="Activo")
    # tipo = models.CharField(max_length=20, default='Fija')

    estado = models.CharField(max_length=20, choices=STATUS_CHOICES, default='offline')
    ultimo_error = models.CharField(max_length=255, blank=True)
    modelo = models.CharField(max_length=100, blank=True)
    serial = models.CharField(max_length=150, blank=True)
    firmware = models.CharField(max_length=100, blank=True)
    mac = models.CharField(max_length=40, blank=True)
    uptime_segundos = models.PositiveBigIntegerField(null=True, blank=True)
    ram_usada_mb = models.FloatField(null=True, blank=True)
    ram_total_mb = models.FloatField(null=True, blank=True)
    hora_nvr = models.CharField(max_length=60, blank=True)
    modo_hora = models.CharField(max_length=30, blank=True)

    hdd_ok = models.PositiveIntegerField(default=0)
    hdd_total = models.PositiveIntegerField(default=0)
    hdd_capacidad_gb = models.FloatField(default=0.0)

    camaras_total = models.PositiveIntegerField(default=0)
    camaras_online = models.PositiveIntegerField(default=0)
    camaras_offline = models.PositiveIntegerField(default=0)
    min_dias_retencion = models.IntegerField(null=True, blank=True)

    ultima_sync = models.DateTimeField(null=True, blank=True)
    ultima_sync_retencion = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "NVR / DVR"
        verbose_name_plural = "NVRs / DVRs"
        ordering = ['nombre', 'id']

    def save(self, *args, **kwargs):
        from panel.radio_utils import encrypt_password
        if self.password:
            self.password = encrypt_password(self.password)
        super().save(*args, **kwargs)

    def get_plain_password(self):
        from panel.radio_utils import decrypt_password
        return decrypt_password(self.password)

    @property
    def base_url(self):
        return f"{self.protocolo}://{(self.host or '').strip()}:{self.port}"

    def __str__(self):
        return f"{self.nombre} ({self.host}:{self.port})"


class NVRChannel(models.Model):

    nvr = models.ForeignKey(
        NVRDevice,
        on_delete=models.CASCADE,
        related_name='canales',
        verbose_name="NVR / DVR",
    )
    channel_id = models.PositiveIntegerField(verbose_name="ID Canal")
    track_id = models.CharField(max_length=20, blank=True)
    nombre = models.CharField(max_length=200, verbose_name="Nombre")
    ip = models.CharField(max_length=64, blank=True, verbose_name="IP cámara")
    online = models.BooleanField(default=False, verbose_name="En línea")
    primera_grabacion = models.DateTimeField(null=True, blank=True)
    dias_retencion = models.IntegerField(null=True, blank=True)
    ultima_sync = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "Canal NVR"
        verbose_name_plural = "Canales NVR"
        unique_together = ('nvr', 'channel_id')
        ordering = ['channel_id']

    def __str__(self):
        estado = 'ONLINE' if self.online else 'OFFLINE'
        return f"{self.nvr.nombre} · CH {self.channel_id} ({estado})"


class NVRDisk(models.Model):

    nvr = models.ForeignKey(
        NVRDevice,
        on_delete=models.CASCADE,
        related_name='discos',
        verbose_name="NVR / DVR",
    )
    hdd_id = models.PositiveIntegerField(verbose_name="ID Disco")
    nombre = models.CharField(max_length=100, blank=True)
    estado = models.CharField(max_length=50, default='unknown')
    capacidad_gb = models.FloatField(default=0.0)
    libre_gb = models.FloatField(default=0.0)

    class Meta:
        verbose_name = "Disco NVR"
        verbose_name_plural = "Discos NVR"
        unique_together = ('nvr', 'hdd_id')
        ordering = ['hdd_id']

    def __str__(self):
        return f"{self.nvr.nombre} · HDD {self.hdd_id} ({self.estado})"


class NVRAlert(models.Model):

    EVENT_CHOICES = [
        ('offline', 'Cámara caída'),
        ('online', 'Cámara recuperada'),
        ('nvr_offline', 'NVR sin conexión'),
        ('hdd_error', 'Error en disco duro'),
    ]

    nvr = models.ForeignKey(
        NVRDevice,
        on_delete=models.CASCADE,
        related_name='alertas',
        verbose_name="NVR / DVR",
    )
    channel_id = models.PositiveIntegerField(null=True, blank=True, verbose_name="ID Canal")
    hdd_id = models.PositiveIntegerField(null=True, blank=True, verbose_name="ID Disco")
    channel_name = models.CharField(max_length=200, blank=True, verbose_name="Nombre cámara / disco")
    channel_ip = models.CharField(max_length=64, blank=True, verbose_name="IP cámara")
    detail = models.CharField(max_length=255, blank=True, verbose_name="Detalle")
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES, default='offline')
    visto = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Alerta NVR"
        verbose_name_plural = "Alertas NVR"
        ordering = ['-created_at', '-id']

    def __str__(self):
        if self.event_type == 'nvr_offline':
            return f"{self.nvr.nombre} (NVR sin conexión)"
        if self.event_type == 'hdd_error':
            return f"{self.nvr.nombre} · HDD {self.hdd_id} (error)"
        return f"{self.nvr.nombre} · CH {self.channel_id} ({self.event_type})"
