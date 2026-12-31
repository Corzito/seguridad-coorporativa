from django.urls import path
from . import views

app_name = 'nvrs'

urlpatterns = [
    path('', views.index, name='index'),
    path('api/', views.api_nvrs, name='api_list'),
    path('api/sync-all/', views.api_sync_all, name='api_sync_all'),
    path('api/sync-all/status/', views.api_sync_all_status, name='api_sync_all_status'),
    path('api/<int:nvr_id>/', views.api_nvrs, name='api_detail'),
    path('api/<int:nvr_id>/sync/', views.api_sync_nvr, name='api_sync'),
    path('api/<int:nvr_id>/canales/<int:channel_id>/snapshot/', views.api_channel_snapshot, name='api_snapshot'),
    path('api/alertas/marcar-vistas/', views.api_mark_alerts_seen, name='api_alerts_mark_seen'),
]
