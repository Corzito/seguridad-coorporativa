from django.contrib import admin
from .models import NVRDevice, NVRChannel, NVRDisk


class NVRChannelInline(admin.TabularInline):
    model = NVRChannel
    extra = 0
    readonly_fields = ('channel_id', 'track_id', 'nombre', 'ip', 'online', 'primera_grabacion', 'dias_retencion', 'ultima_sync')
    can_delete = False


class NVRDiskInline(admin.TabularInline):
    model = NVRDisk
    extra = 0
    readonly_fields = ('hdd_id', 'nombre', 'estado', 'capacidad_gb', 'libre_gb')
    can_delete = False


@admin.register(NVRDevice)
class NVRDeviceAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'ubicacion', 'host', 'port', 'estado', 'camaras_online', 'camaras_total', 'hdd_ok', 'hdd_total', 'min_dias_retencion', 'ultima_sync')
    list_filter = ('estado', 'activo', 'protocolo')
    search_fields = ('nombre', 'ubicacion', 'host', 'modelo', 'serial')
    readonly_fields = ('estado', 'ultimo_error', 'modelo', 'serial', 'firmware', 'mac', 'uptime_segundos', 'ram_usada_mb', 'ram_total_mb', 'hora_nvr', 'modo_hora', 'hdd_ok', 'hdd_total', 'hdd_capacidad_gb', 'camaras_total', 'camaras_online', 'camaras_offline', 'min_dias_retencion', 'ultima_sync', 'created_at')
    inlines = [NVRDiskInline, NVRChannelInline]
