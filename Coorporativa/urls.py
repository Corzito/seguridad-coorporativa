from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
    path('', views.home, name='home'),
    path('novedad/nueva/', views.novedad_nueva, name='novedad_nueva'),
    path('novedades/', views.novedad_lista, name='novedad_lista'),
    path('novedad/<int:pk>/', views.novedad_detalle, name='novedad_detalle'),
    path('novedad/<int:pk>/pdf/', views.novedad_pdf, name='novedad_pdf'),
    path('camaras/fuera-servicio/', views.camaras_fuera_servicio, name='camaras_fuera_servicio'),

    # ========== DASHBOARD ADMIN (ADMIN y CONSULTOR) ==========
    path('admin-dashboard/', views.dashboard_admin, name='dashboard_admin'),

    # Bitacora de movimientos (ADMIN y CONSULTOR)
    path('bitacora/', views.bitacora, name='bitacora'),

    # Gestion de camaras (solo ADMIN)
    path('camaras/gestion/', views.camara_gestion, name='camara_gestion'),
    path('camaras/nueva/', views.camara_crear, name='camara_crear'),
    path('camaras/<int:pk>/editar/', views.camara_editar, name='camara_editar'),
    path('camaras/<int:pk>/toggle/', views.camara_toggle, name='camara_toggle'),
    path('camaras/<int:pk>/eliminar/', views.camara_eliminar, name='camara_eliminar'),
    path('camaras/accion-masiva/', views.camara_accion_masiva, name='camara_accion_masiva'),
    path('camaras/carga-masiva/', views.camara_carga_masiva, name='camara_carga_masiva'),
    # URLs de grabacion de camaras (90 dias)
    path('grabacion/', views.grabacion_lista, name='grabacion_lista'),
    path('grabacion/camara/<int:camara_id>/', views.grabacion_detalle, name='grabacion_detalle'),
    path('grabacion/camara/<int:camara_id>/iniciar/', views.grabacion_iniciar, name='grabacion_iniciar'),
    path('grabacion/iniciar-multiple/', views.grabacion_iniciar_multiple, name='grabacion_iniciar_multiple'),
    path('grabacion/cerrar-multiple/', views.grabacion_cerrar_multiple, name='grabacion_cerrar_multiple'),
    path('grabacion/registro/<int:registro_id>/cerrar/', views.grabacion_cerrar, name='grabacion_cerrar'),
   
    

    # Mantenimientos programados (ADMIN y OPERADOR)
    path('mantenimientos/', views.mantenimiento_lista, name='mantenimiento_lista'),
    path('mantenimientos/nuevo/', views.mantenimiento_crear, name='mantenimiento_crear'),
    path('mantenimientos/<int:pk>/completar/', views.mantenimiento_completar, name='mantenimiento_completar'),
    path('mantenimientos/<int:pk>/observacion/', views.mantenimiento_observacion, name='mantenimiento_observacion'),
    path('mantenimientos/<int:pk>/eliminar/', views.mantenimiento_eliminar, name='mantenimiento_eliminar'),

    # Reportes exportables (ADMIN y CONSULTOR)
    path('admin-dashboard/reporte/excel/', views.reporte_excel, name='reporte_excel'),
    path('admin-dashboard/reporte/pdf/', views.reporte_pdf, name='reporte_pdf'),

    # ========== GESTION DE USUARIOS (solo ADMIN) ==========
    path('usuarios/', views.usuarios_lista, name='usuarios_lista'),
    path('usuarios/nuevo/', views.usuario_crear, name='usuario_crear'),
    path('usuarios/<int:pk>/editar/', views.usuario_editar, name='usuario_editar'),
    path('usuarios/<int:pk>/eliminar/', views.usuario_eliminar, name='usuario_eliminar'),

    # ========== API (selects en cascada) ==========
    path('api/plantas/<int:ubicacion_id>/', views.api_plantas_por_ubicacion, name='api_plantas'),
    path('api/camaras/<int:planta_id>/', views.api_camaras_por_planta, name='api_camaras'),
]