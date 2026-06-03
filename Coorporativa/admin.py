from django.contrib import admin
from .models import Ubicacion, Planta, Camara, Novedad


# ============================================================
# UBICACION
# ============================================================
@admin.register(Ubicacion)
class UbicacionAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'descripcion', 'total_plantas', 'activo')
    list_filter = ('activo',)
    search_fields = ('nombre',)
    ordering = ('nombre',)

    def total_plantas(self, obj):
        return obj.plantas.count()
    total_plantas.short_description = "Total Plantas"


# ============================================================
# PLANTA
# ============================================================
@admin.register(Planta)
class PlantaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'ubicacion', 'area', 'total_camaras', 'activo')
    list_filter = ('ubicacion', 'area', 'activo')
    search_fields = ('nombre', 'ubicacion__nombre')
    ordering = ('ubicacion__nombre', 'nombre')
    autocomplete_fields = ['ubicacion']


# ============================================================
# CAMARA
# ============================================================
@admin.register(Camara)
class CamaraAdmin(admin.ModelAdmin):
    list_display = ('canal', 'nombre', 'planta', 'ubicacion_display', 'tipo', 'activo', 'fuera_de_servicio_display')
    list_filter = ('planta__ubicacion', 'planta', 'tipo', 'activo')
    search_fields = ('canal', 'nombre', 'planta__nombre', 'planta__ubicacion__nombre')
    ordering = ('planta__ubicacion__nombre', 'planta__nombre', 'canal')
    autocomplete_fields = ['planta']
    list_per_page = 50

    def ubicacion_display(self, obj):
        return obj.planta.ubicacion.nombre
    ubicacion_display.short_description = "Ubicacion"
    ubicacion_display.admin_order_field = 'planta__ubicacion__nombre'

    def fuera_de_servicio_display(self, obj):
        return "SI" if obj.fuera_de_servicio else "NO"
    fuera_de_servicio_display.short_description = "Fuera de servicio"


# ============================================================
# NOVEDAD
# ============================================================
@admin.register(Novedad)
class NovedadAdmin(admin.ModelAdmin):
    list_display = (
        'fecha',
        'planta',
        'total_camaras_afectadas',
        'categoria',
        'subcategoria',
        'hora_falla',
        'hora_restablecimiento',
        'duracion_formateada',
        'esta_activa_display',
        'reportado_por',
    )
    
    list_filter = ('categoria', 'subcategoria', 'fecha', 'camaras__planta__ubicacion')
    search_fields = ('camaras__nombre', 'camaras__canal', 'planta__nombre', 'reportado_por', 'observaciones')
    ordering = ('-fecha', '-hora_falla')
    date_hierarchy = 'fecha'
    # filter_horizontal = ['camaras']
    autocomplete_fields = ['planta']
    readonly_fields = ('duracion', 'fecha_creacion', 'fecha_actualizacion')

    fieldsets = (
        ('Informacion de la falla', {
            'fields': ('camara', 'categoria', 'subcategoria', 'fecha')
        }),
        ('Tiempos', {
            'fields': ('hora_falla', 'hora_restablecimiento', 'duracion')
        }),
        ('Detalles', {
            'fields': ('observaciones', 'reportado_por')
        }),
        ('Metadata', {
            'fields': ('fecha_creacion', 'fecha_actualizacion'),
            'classes': ('collapse',)
        }),
    )

    def esta_activa_display(self, obj):
        return "ACTIVA" if obj.esta_activa else "RESUELTA"
    esta_activa_display.short_description = "Estado"


# Personalizar el titulo del admin
admin.site.site_header = "Seguridad Corporativa - Gestion de Camaras"
admin.site.site_title = "Camaras Admin"
admin.site.index_title = "Panel de Control"

from .models import PerfilUsuario

@admin.register(PerfilUsuario)
class PerfilUsuarioAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'rol', 'cargo', 'fecha_creacion')
    list_filter = ('rol',)
    search_fields = ('usuario__username', 'cargo')
    autocomplete_fields = ['usuario']
    list_editable = ('rol',)