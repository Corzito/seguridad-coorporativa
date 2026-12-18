from datetime import timedelta, date
from io import BytesIO
from textwrap import wrap
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.urls import reverse_lazy
from django.utils import timezone
from django.db.models import Count, Avg, Q, F
from django.db.models.functions import TruncDate
from .models import Ubicacion, Planta, Camara, Novedad
from .forms import NovedadForm, SUBCATEGORIAS_POR_CATEGORIA

# ============================================================
# HELPER: Registrar evento de auditoria
# ============================================================
def registrar_auditoria(request, accion, detalle=''):
    """Guarda un registro de auditoria."""
    try:
        from Coorporativa.models import RegistroAuditoria
        ip = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if ip:
            ip = ip.split(',')[0].strip()
        else:
            ip = request.META.get('REMOTE_ADDR', '')

        usuario = request.user if request.user.is_authenticated else None
        username = request.user.username if request.user.is_authenticated else 'Anonimo'

        RegistroAuditoria.objects.create(
            usuario=usuario,
            username_texto=username,
            accion=accion,
            detalle=detalle[:255],
            ip=ip or None,
        )
    except Exception:
        pass  # No romper la app si falla el log

# ============================================================
# DECORADORES Y HELPERS DE PERMISOS
# ============================================================
from functools import wraps
from django.shortcuts import redirect

def admin_required(view_func):
    """Decorador que restringe acceso solo a usuarios con rol ADMIN."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        try:
            if request.user.perfil.es_admin:
                return view_func(request, *args, **kwargs)
            else:
                messages.error(request, "Acceso denegado. Esta seccion es solo para administradores.")
                return redirect('home')
        except Exception:
            messages.error(request, "Tu usuario no tiene un perfil configurado. Contacta al administrador.")
            return redirect('home')
    return wrapper

def admin_o_consultor_required(view_func):
    """Permite acceso a ADMIN y CONSULTOR (solo lectura)."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        try:
            if request.user.perfil.puede_ver_admin:
                return view_func(request, *args, **kwargs)
            else:
                messages.error(request, "Acceso denegado. Esta seccion es solo para administradores.")
                return redirect('home')
        except Exception:
            messages.error(request, "Tu usuario no tiene un perfil configurado.")
            return redirect('home')
    return wrapper

def admin_o_operador_required(view_func):
    """Permite acceso a ADMIN y OPERADOR (excluye CONSULTOR solo lectura)."""
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        try:
            if request.user.perfil.es_admin or request.user.perfil.es_operador:
                return view_func(request, *args, **kwargs)
            else:
                messages.error(request, "Acceso denegado. No tienes permiso para acceder a esta seccion.")
                return redirect('home')
        except Exception:
            messages.error(request, "Tu usuario no tiene un perfil configurado. Contacta al administrador.")
            return redirect('home')
    return wrapper

# ============================================================
# AUTENTICACION
# ============================================================
class CustomLoginView(LoginView):
    template_name = 'auth/login.html'
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        registrar_auditoria(self.request, 'LOGIN', f'Inicio de sesion de {self.request.user.username}')
        return response

    def get_success_url(self):
        return reverse_lazy('home')


# ============================================================
# DASHBOARD
# ============================================================
@login_required
def home(request):
    """Dashboard principal con metricas en tiempo real."""
    hoy = timezone.localdate()
    hace_7_dias = hoy - timedelta(days=7)
    hace_30_dias = hoy - timedelta(days=30)
    hace_14_dias = hoy - timedelta(days=13)
    total_camaras = Camara.objects.filter(activo=True).count()
    # Usar NovedadCamara (modelo nuevo) para saber el estado REAL de cada camara
    from Coorporativa.models import NovedadCamara
    camaras_caidas_ids = (
        NovedadCamara.objects
        .filter(hora_restablecimiento__isnull=True)
        .values_list('camara_id', flat=True)
        .distinct()
    )
    total_caidas = Camara.objects.filter(id__in=camaras_caidas_ids).count()
    total_operativas = total_camaras - total_caidas

    porcentaje_operativas = round((total_operativas / total_camaras * 100), 1) if total_camaras else 0

    novedades_hoy = Novedad.objects.filter(fecha=hoy).count()
    novedades_ayer = Novedad.objects.filter(fecha=hoy - timedelta(days=1)).count()
    diff_hoy_ayer = novedades_hoy - novedades_ayer

    novedades_resueltas_mes = Novedad.objects.filter(
        fecha__gte=hace_30_dias,
        hora_restablecimiento__isnull=False,
        duracion__isnull=False,
    )
    promedio_resolucion = novedades_resueltas_mes.aggregate(avg=Avg('duracion'))['avg']
    if promedio_resolucion:
        total_seg = int(promedio_resolucion.total_seconds())
        horas = total_seg // 3600
        minutos = (total_seg % 3600) // 60
        promedio_str = f"{horas}h {minutos:02d}m"
    else:
        promedio_str = "—"

    novedades_por_dia_qs = (
        Novedad.objects
        .filter(fecha__gte=hace_14_dias)
        .values('fecha')
        .annotate(total=Count('id'))
        .order_by('fecha')
    )
    mapa_por_dia = {item['fecha']: item['total'] for item in novedades_por_dia_qs}

    meses_cortos = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
    serie_dias = []
    for i in range(14):
        d = hace_14_dias + timedelta(days=i)
        mes_txt = meses_cortos[d.month - 1]
        serie_dias.append({
            'fecha': f"{d.day:02d} {mes_txt}",
            'fecha_full': f"{d.day:02d} {mes_txt} {d.year}",
            'total': mapa_por_dia.get(d, 0),
        })
    max_serie = max((d['total'] for d in serie_dias), default=0) or 1

    distribucion_qs = (
        Novedad.objects
        .filter(fecha__gte=hace_30_dias)
        .values('categoria')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    total_distribucion = sum(item['total'] for item in distribucion_qs) or 1
    categorias_dict = dict(Novedad.CATEGORIA_CHOICES)
    iconos_cat = {
        'ENERGIA': 'bi-lightning-charge-fill',
        'INTERNET': 'bi-wifi',
        'SISTEMAS': 'bi-cpu-fill',
    }
    distribucion = []
    for item in distribucion_qs:
        distribucion.append({
            'codigo': item['categoria'],
            'nombre': categorias_dict.get(item['categoria'], item['categoria']),
            'total': item['total'],
            'porcentaje': round(item['total'] / total_distribucion * 100, 1),
            'icono': iconos_cat.get(item['categoria'], 'bi-tag-fill'),
        })
    if not distribucion:
        for cod, nombre in Novedad.CATEGORIA_CHOICES:
            distribucion.append({
                'codigo': cod,
                'nombre': nombre,
                'total': 0,
                'porcentaje': 0,
                'icono': iconos_cat.get(cod, 'bi-tag-fill'),
            })

    alertas_activas = (
        Novedad.objects
        .filter(hora_restablecimiento__isnull=True)
        .select_related('planta__ubicacion')
        .prefetch_related('camaras')
        .order_by('-fecha', '-hora_falla')[:8]
    )

    top_plantas_qs = (
        Novedad.objects
        .filter(fecha__gte=hace_30_dias, planta__isnull=False)
        .values('planta__id', 'planta__nombre', 'planta__ubicacion__nombre')
        .annotate(total=Count('id'))
        .order_by('-total')[:5]
    )
    top_plantas = [
        {
            'nombre': p['planta__nombre'],
            'ubicacion': p['planta__ubicacion__nombre'],
            'total': p['total'],
        }
        for p in top_plantas_qs
    ]
    max_top_plantas = max((p['total'] for p in top_plantas), default=0) or 1

    ultimas_novedades = (
        Novedad.objects
        .select_related('planta__ubicacion')
        .prefetch_related('camaras')
        .order_by(F('hora_restablecimiento').asc(nulls_first=True), '-fecha', '-hora_falla', '-id')[:10]
    )

    contexto = {
        'total_camaras': total_camaras,
        'total_operativas': total_operativas,
        'total_caidas': total_caidas,
        'porcentaje_operativas': porcentaje_operativas,
        'novedades_hoy': novedades_hoy,
        'diff_hoy_ayer': diff_hoy_ayer,
        'promedio_str': promedio_str,
        'novedades_resueltas_mes_count': novedades_resueltas_mes.count(),
        'total_ubicaciones': Ubicacion.objects.count(),
        'total_plantas': Planta.objects.filter(activo=True).count(),
        'total_novedades_mes': Novedad.objects.filter(fecha__gte=hace_30_dias).count(),
        'total_novedades_semana': Novedad.objects.filter(fecha__gte=hace_7_dias).count(),
        'serie_dias': serie_dias,
        'max_serie': max_serie,
        'distribucion': distribucion,
        'alertas_activas': alertas_activas,
        'top_plantas': top_plantas,
        'max_top_plantas': max_top_plantas,
        'ultimas_novedades': ultimas_novedades,
        'fecha_actual': hoy,
    }
    return render(request, 'dashboard.html', contexto)


# ============================================================
# NOVEDADES
# ============================================================
@login_required
def novedad_nueva(request):
    """Formulario para reportar una nueva novedad (puede afectar varias camaras)."""
    if request.method == 'POST':
        # === GUARDADO MANUAL: tomamos los IDs de camaras del POST directamente ===
        camaras_ids = request.POST.getlist('camaras')

        form = NovedadForm(request.POST)
        if form.is_valid() and camaras_ids:
            novedad = form.save(commit=False)
            novedad.hora_falla = timezone.localtime().time().replace(microsecond=0)
            if not novedad.reportado_por:
                novedad.reportado_por = request.user.username
            novedad.save()

            # Guardamos las camaras (acepta multi-planta)
            camaras_validas = Camara.objects.filter(
                id__in=camaras_ids,
                activo=True
            )
            novedad.creado_por_rol = 'ADMIN' if request.user.perfil.es_admin else 'OPERADOR'
            novedad.save()

            # Crear los NovedadCamara para cada camara (estado inicial: caida)
            from Coorporativa.models import NovedadCamara
            NovedadCamara.objects.filter(novedad=novedad).delete()
            for cam in camaras_validas:
                NovedadCamara.objects.create(novedad=novedad, camara=cam)

            # Plantas afectadas (unicas)
            plantas_afectadas = set(cam.planta.nombre for cam in camaras_validas if cam.planta)
            num_plantas = len(plantas_afectadas)
            num_cam = camaras_validas.count()

            registrar_auditoria(request, 'CREAR_NOVEDAD', f'Novedad #{novedad.id} ({num_cam} camaras en {num_plantas} planta(s))')

            if num_plantas <= 1:
                planta_txt = novedad.planta.nombre if novedad.planta else "—"
                messages.success(request, f"Novedad registrada. Afecto {num_cam} camara{'s' if num_cam != 1 else ''} en {planta_txt}.")
            else:
                messages.success(request, f"Novedad registrada. Afecto {num_cam} camaras en {num_plantas} plantas: {', '.join(plantas_afectadas)}.")
            return redirect('home')
        else:
            if not camaras_ids:
                messages.error(request, "Debes seleccionar al menos una camara afectada.")
            else:
                messages.error(request, "Revisa los campos del formulario, hay datos incorrectos o faltantes.")
    else:
        form = NovedadForm(initial={
            'fecha': timezone.localdate(),
            'hora_falla': timezone.localtime().strftime('%H:%M'),
            'reportado_por': request.user.username,
        })

    contexto = {
        'form': form,
        'subcategorias_por_categoria': SUBCATEGORIAS_POR_CATEGORIA,
    }
    return render(request, 'novedad_form.html', contexto)


@login_required
def novedad_lista(request):
    """Lista de novedades con filtros y paginacion."""
    from django.core.paginator import Paginator

    # Ordenar: 1) Activas primero (nuevas arriba, viejas despues), 2) Resueltas al final
    from django.db.models import F
    # Ordenar: 1) Activas primero (nuevas arriba), 2) Resueltas al final
    qs = Novedad.objects.select_related('planta__ubicacion').prefetch_related('camaras').order_by(F('hora_restablecimiento').asc(nulls_first=True), '-fecha', '-hora_falla')

    # ===== FILTROS =====
    filtro_estado = request.GET.get('estado', '')
    filtro_categoria = request.GET.get('categoria', '')
    filtro_ubicacion = request.GET.get('ubicacion', '')
    filtro_planta = request.GET.get('planta', '')
    filtro_fecha_desde = request.GET.get('fecha_desde', '')
    filtro_fecha_hasta = request.GET.get('fecha_hasta', '')
    filtro_busqueda = request.GET.get('q', '').strip()

    if filtro_estado == 'activa':
        qs = qs.filter(hora_restablecimiento__isnull=True)
    elif filtro_estado == 'resuelta':
        qs = qs.filter(hora_restablecimiento__isnull=False)

    if filtro_categoria:
        qs = qs.filter(categoria=filtro_categoria)

    if filtro_ubicacion:
        qs = qs.filter(planta__ubicacion_id=filtro_ubicacion)

    if filtro_planta:
        qs = qs.filter(planta_id=filtro_planta)

    if filtro_fecha_desde:
        qs = qs.filter(fecha__gte=filtro_fecha_desde)

    if filtro_fecha_hasta:
        qs = qs.filter(fecha__lte=filtro_fecha_hasta)

    if filtro_busqueda:
        qs = qs.filter(
            Q(observaciones__icontains=filtro_busqueda) |
            Q(reportado_por__icontains=filtro_busqueda) |
            Q(camaras__canal__icontains=filtro_busqueda) |
            Q(camaras__nombre__icontains=filtro_busqueda) |
            Q(planta__nombre__icontains=filtro_busqueda)
        ).distinct()

    # ===== ESTADISTICAS RAPIDAS (sobre los filtros aplicados) =====
    total_resultados = qs.count()
    total_activas = qs.filter(hora_restablecimiento__isnull=True).count()
    total_resueltas = total_resultados - total_activas

    # ===== PAGINACION =====
    paginator = Paginator(qs, 20)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    # ===== Para los selects de filtros =====
    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    if filtro_ubicacion:
        plantas = plantas.filter(ubicacion_id=filtro_ubicacion)

    contexto = {
        'page_obj': page_obj,
        'total_resultados': total_resultados,
        'total_activas': total_activas,
        'total_resueltas': total_resueltas,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
        'categorias': Novedad.CATEGORIA_CHOICES,
        'filtros': {
            'estado': filtro_estado,
            'categoria': filtro_categoria,
            'ubicacion': filtro_ubicacion,
            'planta': filtro_planta,
            'fecha_desde': filtro_fecha_desde,
            'fecha_hasta': filtro_fecha_hasta,
            'q': filtro_busqueda,
        },
        'hay_filtros': any([filtro_estado, filtro_categoria, filtro_ubicacion, filtro_planta, filtro_fecha_desde, filtro_fecha_hasta, filtro_busqueda]),
    }
    return render(request, 'novedad_lista.html', contexto)


@login_required
def novedad_pdf(request, pk):
    """Genera un PDF profesional de una novedad."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas

    novedad = get_object_or_404(
        Novedad.objects.select_related('planta__ubicacion').prefetch_related('camaras'),
        pk=pk
    )

    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    azul_oscuro = colors.HexColor('#0F172A')
    azul_corp = colors.HexColor('#A01818')
    azul_claro = colors.HexColor('#FEF2F2')
    gris_texto = colors.HexColor('#334155')
    gris_label = colors.HexColor('#64748B')
    gris_borde = colors.HexColor('#E2E8F0')
    blanco = colors.white
    def pintar_header_empresa():
        """Dibuja el header de empresa en la pagina actual. Devuelve la y donde puede empezar el contenido."""
        p.setFillColor(azul_oscuro)
        p.rect(0, height - 3.2*cm, width, 3.2*cm, fill=1, stroke=0)
        p.setFillColor(azul_corp)
        p.roundRect(2*cm, height - 2.6*cm, 1.4*cm, 1.4*cm, 4, fill=1, stroke=0)
        p.setFillColor(blanco)
        p.setFont("Helvetica-Bold", 14)
        p.drawCentredString(2.7*cm, height - 1.95*cm, "SC")
        p.setFillColor(blanco)
        p.setFont("Helvetica-Bold", 16)
        p.drawString(4*cm, height - 1.7*cm, "SEGURIDAD CORPORATIVA")
        p.setFont("Helvetica", 10)
        p.setFillColor(colors.HexColor('#94A3B8'))
        p.drawString(4*cm, height - 2.2*cm, "Reporte de Novedad - Sistema de Camaras")
        p.setFont("Helvetica-Bold", 9)
        p.setFillColor(colors.HexColor('#94A3B8'))
        p.drawRightString(width - 2*cm, height - 1.7*cm, "REPORTE N")
        p.setFont("Helvetica-Bold", 14)
        p.setFillColor(blanco)
        p.drawRightString(width - 2*cm, height - 2.2*cm, f"#{novedad.id:06d}")
        return height - 4.2*cm

    def nueva_pagina():
        """Crea una pagina nueva con el header de empresa. Devuelve la nueva y."""
        p.showPage()
        return pintar_header_empresa()

    p.setFillColor(azul_oscuro)
    p.rect(0, height - 3.2*cm, width, 3.2*cm, fill=1, stroke=0)

    p.setFillColor(azul_corp)
    p.roundRect(2*cm, height - 2.6*cm, 1.4*cm, 1.4*cm, 4, fill=1, stroke=0)
    p.setFillColor(blanco)
    p.setFont("Helvetica-Bold", 14)
    p.drawCentredString(2.7*cm, height - 1.95*cm, "SC")

    p.setFillColor(blanco)
    p.setFont("Helvetica-Bold", 16)
    p.drawString(4*cm, height - 1.7*cm, "SEGURIDAD CORPORATIVA")
    p.setFont("Helvetica", 10)
    p.setFillColor(colors.HexColor('#94A3B8'))
    p.drawString(4*cm, height - 2.2*cm, "Reporte de Novedad - Sistema de Camaras")

    p.setFont("Helvetica-Bold", 9)
    p.setFillColor(colors.HexColor('#94A3B8'))
    p.drawRightString(width - 2*cm, height - 1.7*cm, "REPORTE N")
    p.setFont("Helvetica-Bold", 14)
    p.setFillColor(blanco)
    p.drawRightString(width - 2*cm, height - 2.2*cm, f"#{novedad.id:06d}")

    y = height - 4.2*cm
    if novedad.esta_activa:
        p.setFillColor(colors.HexColor('#FEF2F2'))
        p.roundRect(2*cm, y, 3.5*cm, 0.7*cm, 4, fill=1, stroke=0)
        p.setFillColor(colors.HexColor('#EF4444'))
        p.setFont("Helvetica-Bold", 9)
        p.drawString(2.3*cm, y + 0.22*cm, "* FALLA ACTIVA")
    else:
        p.setFillColor(colors.HexColor('#ECFDF5'))
        p.roundRect(2*cm, y, 3.5*cm, 0.7*cm, 4, fill=1, stroke=0)
        p.setFillColor(colors.HexColor('#10B981'))
        p.setFont("Helvetica-Bold", 9)
        p.drawString(2.3*cm, y + 0.22*cm, "RESUELTA")

    p.setFont("Helvetica", 8)
    p.setFillColor(gris_label)
    fecha_rep = novedad.fecha_creacion.strftime("%d/%m/%Y %H:%M")
    p.drawRightString(width - 2*cm, y + 0.22*cm, f"Generado: {fecha_rep}")

    y -= 1.2*cm
    p.setFillColor(azul_corp)
    p.setFont("Helvetica-Bold", 11)
    p.drawString(2*cm, y, "INFORMACION GENERAL")
    y -= 0.15*cm
    p.setStrokeColor(azul_corp)
    p.setLineWidth(1.5)
    p.line(2*cm, y, width - 2*cm, y)

    y -= 0.8*cm

    def dibujar_fila(label, valor, y_pos, col=1):
        x_label = 2*cm if col == 1 else 11*cm
        x_value = 4.5*cm if col == 1 else 13.5*cm
        p.setFont("Helvetica", 8)
        p.setFillColor(gris_label)
        p.drawString(x_label, y_pos, label.upper())
        p.setFont("Helvetica-Bold", 10)
        p.setFillColor(gris_texto)
        valor_str = str(valor)[:35]
        p.drawString(x_value, y_pos, valor_str)

    dibujar_fila("DIA", novedad.fecha.strftime("%d/%m/%Y"), y, col=1)
    dibujar_fila("UBICACION", novedad.planta.ubicacion.nombre if novedad.planta else "—", y, col=2)
    y -= 0.7*cm
    dibujar_fila("HORA FALLA", novedad.hora_falla.strftime("%H:%M") if novedad.hora_falla else "—", y, col=1)
    dibujar_fila("PLANTA / SEDE", novedad.planta.nombre if novedad.planta else "—", y, col=2)
    y -= 0.7*cm
    dibujar_fila("HORA REST.", novedad.hora_restablecimiento.strftime("%H:%M") if novedad.hora_restablecimiento else "En curso", y, col=1)
    dibujar_fila("REPORTADO POR", novedad.reportado_por or "—", y, col=2)
    y -= 1.2*cm

    p.setFillColor(azul_claro)
    p.roundRect(2*cm, y - 0.6*cm, width - 4*cm, 1.3*cm, 6, fill=1, stroke=0)
    p.setFont("Helvetica", 8)
    p.setFillColor(azul_corp)
    p.drawString(2.4*cm, y + 0.2*cm, "TIEMPO DE DURACION TOTAL")
    p.setFont("Helvetica-Bold", 18)
    p.setFillColor(azul_oscuro)
    p.drawString(2.4*cm, y - 0.35*cm, novedad.duracion_formateada)
    p.setFont("Helvetica", 8)
    p.setFillColor(azul_corp)
    p.drawRightString(width - 2.4*cm, y + 0.2*cm, "CAMARAS AFECTADAS")
    p.setFont("Helvetica-Bold", 18)
    p.setFillColor(azul_oscuro)
    p.drawRightString(width - 2.4*cm, y - 0.35*cm, str(novedad.total_camaras_afectadas))

    y -= 1.6*cm

    y -= 0.4*cm
    p.setFillColor(azul_corp)
    p.setFont("Helvetica-Bold", 11)
    p.drawString(2*cm, y, "CLASIFICACION DE LA FALLA")
    y -= 0.15*cm
    p.line(2*cm, y, width - 2*cm, y)
    y -= 0.8*cm

    dibujar_fila("CATEGORIA", novedad.get_categoria_display(), y, col=1)
    y -= 0.7*cm
    p.setFont("Helvetica", 8)
    p.setFillColor(gris_label)
    p.drawString(2*cm, y, "SUBCATEGORIA")
    p.setFont("Helvetica-Bold", 10)
    p.setFillColor(gris_texto)
    sub_text = novedad.get_subcategoria_display()
    if len(sub_text) > 75:
        sub_text = sub_text[:72] + "..."
    p.drawString(4.5*cm, y, sub_text)

    y -= 1*cm

    p.setFillColor(azul_corp)
    p.setFont("Helvetica-Bold", 11)
    p.drawString(2*cm, y, f"DETALLE DE CAMARAS ({novedad.total_camaras_afectadas})")
    y -= 0.15*cm
    p.line(2*cm, y, width - 2*cm, y)
    y -= 0.6*cm

    camaras_estado = list(novedad.camaras_estado.select_related('camara').all().order_by('camara__canal'))
    camaras = camaras_estado  # mantener compatibilidad

    if not camaras:
        p.setFillColor(colors.HexColor('#FEF2F2'))
        p.roundRect(2*cm, y - 0.8*cm, width - 4*cm, 1*cm, 6, fill=1, stroke=0)
        p.setFont("Helvetica-Bold", 10)
        p.setFillColor(colors.HexColor('#991B1B'))
        p.drawString(2.5*cm, y - 0.3*cm, "! Esta novedad no tiene camaras vinculadas")
        p.setFont("Helvetica", 8)
        p.setFillColor(colors.HexColor('#7F1D1D'))
        p.drawString(2.5*cm, y - 0.65*cm, "Es posible que sea un registro antiguo creado antes de la actualizacion del sistema.")
        y -= 1.3*cm
    else:
        p.setFillColor(colors.HexColor('#F1F5F9'))
        p.rect(2*cm, y - 0.5*cm, width - 4*cm, 0.55*cm, fill=1, stroke=0)
        p.setFont("Helvetica-Bold", 8)
        p.setFillColor(gris_label)
        p.drawString(2.2*cm, y - 0.32*cm, "#")
        p.drawString(3*cm, y - 0.32*cm, "CANAL")
        p.drawString(6.5*cm, y - 0.32*cm, "NOMBRE / UBICACION FISICA")
        p.drawString(14*cm, y - 0.32*cm, "ESTADO")
        p.drawString(17*cm, y - 0.32*cm, "HORA REST.")

        y -= 0.85*cm

        for idx, nc in enumerate(camaras_estado, start=1):
            cam = nc.camara
         # SALTO DE PAGINA AUTOMATICO si no queda espacio
            if y < 4*cm:
                y = nueva_pagina()
                # Reimprimir header de tabla en pagina nueva
                p.setFillColor(colors.HexColor('#F1F5F9'))
                p.rect(2*cm, y - 0.5*cm, width - 4*cm, 0.55*cm, fill=1, stroke=0)
                p.setFont("Helvetica-Bold", 8)
                p.setFillColor(gris_label)
                p.drawString(2.2*cm, y - 0.32*cm, "#")
                p.drawString(3*cm, y - 0.32*cm, "CANAL")
                p.drawString(6.5*cm, y - 0.32*cm, "NOMBRE / UBICACION FISICA")
                p.drawString(14*cm, y - 0.32*cm, "ESTADO")
                p.drawString(17*cm, y - 0.32*cm, "HORA REST.")
                y -= 0.85*cm
            if idx % 2 == 0:
                p.setFillColor(colors.HexColor('#FAFBFC'))
                p.rect(2*cm, y - 0.18*cm, width - 4*cm, 0.55*cm, fill=1, stroke=0)
            p.setFont("Helvetica", 8)
            p.setFillColor(gris_label)
            p.drawString(2.2*cm, y, f"{idx:02d}")
            p.setFont("Helvetica-Bold", 9)
            p.setFillColor(azul_corp)
            canal_text = (cam.canal or "-")[:18]
            p.drawString(3*cm, y, canal_text)
            p.setFont("Helvetica", 9)
            p.setFillColor(gris_texto)
            nombre = cam.nombre[:45] if len(cam.nombre) > 45 else cam.nombre
            p.drawString(6.5*cm, y, nombre)
            # Planta + ubicacion en linea de abajo (mas pequeno)
            if cam.planta:
                p.setFont("Helvetica-Oblique", 7)
                p.setFillColor(gris_label)
                planta_txt = f"{cam.planta.ubicacion.nombre if cam.planta.ubicacion else ''} > {cam.planta.nombre}"[:55]
                p.drawString(6.5*cm, y - 0.32*cm, planta_txt)
                p.setFont("Helvetica", 9)
                p.setFillColor(gris_texto)
            # ESTADO con color
            p.setFont("Helvetica-Bold", 8)
            if nc.hora_restablecimiento:
                p.setFillColor(colors.HexColor('#059669'))  # verde
                p.drawString(14*cm, y, "OK")
            else:
                p.setFillColor(colors.HexColor('#DC2626'))  # rojo
                p.drawString(14*cm, y, "CAIDA")
            # HORA REST.
            p.setFont("Helvetica", 8)
            p.setFillColor(gris_label)
            if nc.hora_restablecimiento:
                p.drawString(17*cm, y, nc.hora_restablecimiento.strftime("%H:%M"))
            else:
                p.drawString(17*cm, y, "—")
            y -= 0.75*cm

    obs_historial = list(novedad.observaciones_historial.all())
    if (novedad.observaciones or obs_historial) and y > 4*cm:
        y -= 0.3*cm
        p.setFillColor(azul_corp)
        p.setFont("Helvetica-Bold", 11)
        p.drawString(2*cm, y, "HISTORIAL DE OBSERVACIONES")
        y -= 0.15*cm
        p.line(2*cm, y, width - 2*cm, y)
        y -= 0.6*cm
        if novedad.observaciones:
            p.setFont("Helvetica-Bold", 8)
            p.setFillColor(colors.HexColor("#991B1B"))
            p.drawString(2*cm, y, "OBS INICIAL: " + str(novedad.reportado_por or "-"))
            y -= 0.4*cm
            p.setFont("Helvetica", 9)
            p.setFillColor(gris_texto)
            for linea in wrap(novedad.observaciones, width=110)[:3]:
                p.drawString(2.2*cm, y, linea)
                y -= 0.4*cm
            y -= 0.2*cm
        for obs in obs_historial:
            if y < 3*cm:
                y = nueva_pagina()
                p.setFillColor(azul_corp)
                p.setFont("Helvetica-Bold", 11)
                p.drawString(2*cm, y, "HISTORIAL DE OBSERVACIONES (continuacion)")
                y -= 0.15*cm
                p.line(2*cm, y, width - 2*cm, y)
                y -= 0.6*cm
            p.setFont("Helvetica-Bold", 8)
            p.setFillColor(colors.HexColor("#1E40AF"))
            p.drawString(2*cm, y, "OBS AGREGADA: " + str(obs.autor or "-") + " - " + obs.fecha_hora.strftime("%d/%m/%Y %H:%M"))
            y -= 0.4*cm
            p.setFont("Helvetica", 9)
            p.setFillColor(gris_texto)
            for linea in wrap(obs.texto, width=110)[:3]:
                p.drawString(2.2*cm, y, linea)
                y -= 0.4*cm
            y -= 0.2*cm

    p.setStrokeColor(gris_borde)
    p.setLineWidth(0.5)
    p.line(2*cm, 2*cm, width - 2*cm, 2*cm)
    p.setFont("Helvetica", 7)
    p.setFillColor(gris_label)
    p.drawString(2*cm, 1.5*cm, "Documento generado automaticamente por el Sistema de Gestion de Camaras - Seguridad Corporativa")
    p.drawRightString(width - 2*cm, 1.5*cm, "Pagina 1 de 1")
    p.drawString(2*cm, 1.1*cm, f"Descargado por: {request.user.username}  |  Fecha descarga: {timezone.localtime().strftime('%d/%m/%Y %H:%M')}")

    p.showPage()
    p.save()

    pdf = buffer.getvalue()
    buffer.close()

    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="Novedad_{novedad.id:06d}_{novedad.fecha}.pdf"'
    return response


@login_required
def novedad_detalle(request, pk):
    """Vista de detalle de novedad con opcion para resolverla."""
    novedad = get_object_or_404(
        Novedad.objects.select_related('planta__ubicacion').prefetch_related('camaras'),
        pk=pk
    )

    # Si el usuario manda POST con accion=resolver, marcamos la hora actual como restablecimiento
    if request.method == 'POST':
        accion = request.POST.get('accion')

        if request.user.perfil.solo_lectura:
            messages.error(request, "Los consultores no pueden modificar novedades.")
            return redirect('novedad_detalle', pk=novedad.pk)

        if accion == 'resolver':
            if novedad.esta_activa:
                novedad.hora_restablecimiento = timezone.localtime().time().replace(microsecond=0)
                novedad.save()
                registrar_auditoria(request, 'RESOLVER_NOVEDAD', f'Resolvio novedad #{novedad.id}')
                messages.success(
                    request,
                    f"Novedad #{novedad.id:04d} marcada como RESUELTA. Las {novedad.total_camaras_afectadas} camaras ya estan operativas."
                )
            else:
                messages.warning(request, "Esta novedad ya estaba resuelta.")
            return redirect('novedad_detalle', pk=novedad.pk)
        elif accion == 'restablecer_parcial':
            from Coorporativa.models import NovedadCamara
            camaras_ids = request.POST.getlist('camaras_restablecidas')
            categoria_modal = request.POST.get('categoria', '').strip()
            subcategoria_modal = request.POST.get('subcategoria', '').strip()
            if not camaras_ids:
                messages.error(request, "Debes seleccionar al menos una camara.")
                return redirect('novedad_detalle', pk=novedad.pk)
            if not categoria_modal or not subcategoria_modal:
                messages.error(request, "Debes seleccionar la categoría y subcategoría de la falla.")
                return redirect('novedad_detalle', pk=novedad.pk)
            # Guardar categoria y subcategoria en la novedad
            novedad.categoria = categoria_modal
            novedad.subcategoria = subcategoria_modal
            novedad.save(update_fields=['categoria', 'subcategoria'])
            ahora = timezone.localtime()
            hora_obj = ahora.time().replace(microsecond=0)
            actualizadas = 0
            for cam_id in camaras_ids:
                nc = NovedadCamara.objects.filter(
                    novedad=novedad,
                    camara_id=cam_id,
                    hora_restablecimiento__isnull=True
                ).first()
                if nc:
                    nc.hora_restablecimiento = hora_obj
                    nc.restablecida_por = request.user.username
                    nc.fecha_restablecimiento = ahora
                    nc.save()
                    actualizadas += 1
            # Si TODAS las camaras de la novedad ya estan restablecidas, cerrar la novedad
            pendientes = NovedadCamara.objects.filter(
                novedad=novedad,
                hora_restablecimiento__isnull=True
            ).count()
            if pendientes == 0 and actualizadas > 0:
                novedad.hora_restablecimiento = hora_obj
                novedad.save()
                registrar_auditoria(request, 'RESOLVER_NOVEDAD', f'Resolvio novedad #{novedad.id} (todas las camaras restablecidas)')
                messages.success(
                    request,
                    f"Se restablecieron las ultimas {actualizadas} camaras. Novedad #{novedad.id:04d} CERRADA."
                )
            elif actualizadas > 0:
                registrar_auditoria(request, 'OTRO', f'Restablecio {actualizadas} camaras de novedad #{novedad.id}')
                messages.success(
                    request,
                    f"Se restablecieron {actualizadas} camaras. Quedan {pendientes} pendientes."
                )
            else:
                messages.warning(request, "No se pudo restablecer ninguna camara (quizas ya estaban marcadas).")
            return redirect('novedad_detalle', pk=novedad.pk)

        elif accion == 'reabrir':
            if not novedad.esta_activa:
                novedad.hora_restablecimiento = None
                novedad.duracion = None
                novedad.save()
                registrar_auditoria(request, 'REABRIR_NOVEDAD', f'Reabrio novedad #{novedad.id}')
                messages.info(request, f"Novedad #{novedad.id:04d} reabierta como ACTIVA.")
            return redirect('novedad_detalle', pk=novedad.pk)
        elif accion == 'agregar_observacion':
            texto = request.POST.get('nueva_observacion', '').strip()
            if texto:
                from Coorporativa.models import ObservacionNovedad
                ObservacionNovedad.objects.create(
                    novedad=novedad,
                    texto=texto,
                    autor=request.user.username,
                )
                registrar_auditoria(request, 'OTRO', f'Agrego observacion a novedad #{novedad.id}')

                # Aviso al admin SOLO si quien comenta es operador (no admin)
                if not request.user.perfil.es_admin:
                    novedad.es_segundo_fallo = True
                    novedad.aviso_visto = False
                    novedad.save(update_fields=['es_segundo_fallo', 'aviso_visto'])

                messages.success(request, "Observacion agregada al historial.")
            else:
                messages.error(request, "Escribe algo en la observacion.")
            return redirect('novedad_detalle', pk=novedad.pk)
    # Si el admin abre un aviso de segundo fallo, lo marcamos como visto (quita el aviso de la campana)
    if novedad.es_segundo_fallo and not novedad.aviso_visto:
        try:
            if request.user.perfil.es_admin:
                novedad.aviso_visto = True
                novedad.save(update_fields=['aviso_visto'])
        except Exception:
            pass
    # Calcular tiempo caida si esta activa
    tiempo_actual = None
    if novedad.esta_activa:
        tiempo_actual = _calcular_tiempo_caida(novedad)

    # Cargar cada camara con su estado individual (restablecida o caida)
    from Coorporativa.models import NovedadCamara
    from collections import OrderedDict
    camaras_con_estado = NovedadCamara.objects.filter(
        novedad=novedad
    ).select_related('camara__planta__ubicacion').order_by('camara__planta__ubicacion__nombre', 'camara__planta__nombre', 'camara__id')
    total_camaras = camaras_con_estado.count()
    camaras_restablecidas = camaras_con_estado.exclude(hora_restablecimiento__isnull=True).count()
    camaras_pendientes = total_camaras - camaras_restablecidas

    # Agrupar por planta para mostrar en bloques
    camaras_por_planta_dict = OrderedDict()
    for nc in camaras_con_estado:
        try:
            planta = nc.camara.planta if nc.camara else None
        except Exception:
            planta = None
        if planta is None:
            key = 'sin-planta'
            nombre = 'Sin planta'
        else:
            try:
                ubi_nombre = planta.ubicacion.nombre if planta.ubicacion else 'Sin ubicacion'
            except Exception:
                ubi_nombre = 'Sin ubicacion'
            key = '%s-%s' % (ubi_nombre, planta.nombre)
            nombre = '%s > %s' % (ubi_nombre, planta.nombre)
        if key not in camaras_por_planta_dict:
            camaras_por_planta_dict[key] = {'nombre': nombre, 'camaras': [], 'pendientes': 0}
        camaras_por_planta_dict[key]['camaras'].append(nc)
        if not nc.hora_restablecimiento:
            camaras_por_planta_dict[key]['pendientes'] += 1
    camaras_por_planta = list(camaras_por_planta_dict.values())
    plantas_afectadas_nombres = [grp['nombre'] for grp in camaras_por_planta]

    contexto = {
        'novedad': novedad,
        'tiempo_actual': tiempo_actual,
        'camaras_con_estado': camaras_con_estado,
        'camaras_por_planta': camaras_por_planta,
        'plantas_afectadas_nombres': plantas_afectadas_nombres,
        'total_camaras': total_camaras,
        'camaras_restablecidas': camaras_restablecidas,
        'camaras_pendientes': camaras_pendientes,
    }
    return render(request, 'novedad_detalle.html', contexto)

# ============================================================
# CAMARAS
# ============================================================
@login_required
def camaras_fuera_servicio(request):
    """Vista de todas las camaras actualmente fuera de servicio."""
    from django.db.models import Min

    # Filtros
    filtro_ubicacion = request.GET.get('ubicacion', '')
    filtro_planta = request.GET.get('planta', '')
    filtro_categoria = request.GET.get('categoria', '')
    filtro_busqueda = request.GET.get('q', '').strip()

    # Camaras que estan REALMENTE caidas (NovedadCamara con hora_restablecimiento vacio)
    from Coorporativa.models import NovedadCamara
    camaras_caidas_ids = set(
        NovedadCamara.objects.filter(
            hora_restablecimiento__isnull=True
        ).values_list('camara_id', flat=True).distinct()
    )
    camaras_caidas_ids.discard(None)

    qs = Camara.objects.filter(
        id__in=camaras_caidas_ids,
        activo=True
    ).select_related('planta__ubicacion').prefetch_related('novedades')

    # Aplicar filtros
    if filtro_ubicacion:
        qs = qs.filter(planta__ubicacion_id=filtro_ubicacion)
    if filtro_planta:
        qs = qs.filter(planta_id=filtro_planta)
    if filtro_busqueda:
        qs = qs.filter(
            Q(canal__icontains=filtro_busqueda) |
            Q(nombre__icontains=filtro_busqueda) |
            Q(planta__nombre__icontains=filtro_busqueda)
        )

    qs = qs.order_by('planta__ubicacion__nombre', 'planta__nombre', 'canal')

 # Agrupar las camaras caidas POR NOVEDAD (una fila por novedad)
    from collections import OrderedDict
    novedades_dict = OrderedDict()
    for cam in qs:
        nc = (
            NovedadCamara.objects.filter(
                camara=cam,
                hora_restablecimiento__isnull=True
            )
            .select_related('novedad__planta__ubicacion')
            .order_by('-novedad__fecha', '-novedad__hora_falla')
            .first()
        )
        nov = nc.novedad if nc else None
        if not nov:
            continue
        if filtro_categoria and nov.categoria != filtro_categoria:
            continue
        if nov.id not in novedades_dict:
            novedades_dict[nov.id] = {
                'novedad': nov,
                'camaras': [],
                'plantas_set': set(),
                'ubicaciones_set': set(),
                'tiempo_caida': _calcular_tiempo_caida(nov),
            }
        novedades_dict[nov.id]['camaras'].append(cam)
        if cam.planta:
            if cam.planta.ubicacion:
                novedades_dict[nov.id]['ubicaciones_set'].add(cam.planta.ubicacion.nombre)
            novedades_dict[nov.id]['plantas_set'].add(
                f"{cam.planta.ubicacion.nombre if cam.planta.ubicacion else 'Sin ubi'} > {cam.planta.nombre}"
            )

    # Convertir a lista para el template
    novedades_lista = []
    for nov_id, data in novedades_dict.items():
        novedades_lista.append({
            'novedad': data['novedad'],
            'camaras': data['camaras'],
            'total_camaras': len(data['camaras']),
            'plantas_lista': sorted(data['plantas_set']),
            'ubicaciones_lista': sorted(data['ubicaciones_set']),
            'tiempo_caida': data['tiempo_caida'],
        })
    # Ordenar novedades_lista: mas recientes arriba (nuevas primero)
    novedades_lista.sort(key=lambda x: (x['novedad'].fecha, x['novedad'].hora_falla), reverse=True)
    # Para compatibilidad con resto del template (estadisticas)
    camaras_lista = []
    for data in novedades_dict.values():
        for cam in data['camaras']:
            camaras_lista.append({
                'camara': cam,
                'novedad': data['novedad'],
                'tiempo_caida': data['tiempo_caida'],
            })

    # Estadisticas
    total_caidas = len(camaras_lista)
    total_camaras = Camara.objects.filter(activo=True).count()
    porcentaje_caidas = round((total_caidas / total_camaras * 100), 1) if total_camaras else 0
    total_operativas = total_camaras - total_caidas

    # Por ubicacion
    por_ubicacion = {}
    for item in camaras_lista:
        if item['camara'].planta and item['camara'].planta.ubicacion:
            ubi = item['camara'].planta.ubicacion.nombre
            por_ubicacion[ubi] = por_ubicacion.get(ubi, 0) + 1
    top_ubicaciones = sorted(por_ubicacion.items(), key=lambda x: -x[1])[:5]

    # Para los selects
    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    if filtro_ubicacion:
        plantas = plantas.filter(ubicacion_id=filtro_ubicacion)

    contexto = {
        'camaras_lista': camaras_lista,
        'novedades_lista': novedades_lista,
        'total_caidas': total_caidas,
        'total_camaras': total_camaras,
        'total_operativas': total_operativas,
        'porcentaje_caidas': porcentaje_caidas,
        'top_ubicaciones': top_ubicaciones,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
        'categorias': Novedad.CATEGORIA_CHOICES,
        'filtros': {
            'ubicacion': filtro_ubicacion,
            'planta': filtro_planta,
            'categoria': filtro_categoria,
            'q': filtro_busqueda,
        },
        'hay_filtros': any([filtro_ubicacion, filtro_planta, filtro_categoria, filtro_busqueda]),
    }
    return render(request, 'camaras_fuera_servicio.html', contexto)


def _calcular_tiempo_caida(novedad):
    """Calcula cuanto tiempo lleva caida una novedad activa."""
    from django.utils import timezone
    from datetime import datetime
    if not novedad.hora_falla or not novedad.fecha:
        return "—"
    inicio = datetime.combine(novedad.fecha, novedad.hora_falla)
    ahora = timezone.localtime().replace(tzinfo=None)
    delta = ahora - inicio
    horas = int(delta.total_seconds() // 3600)
    minutos = int((delta.total_seconds() % 3600) // 60)
    if horas >= 24:
        dias = horas // 24
        horas_rest = horas % 24
        return f"{dias}d {horas_rest}h"
    return f"{horas}h {minutos:02d}m"

# ============================================================
# API (selects en cascada para el formulario)
# ============================================================
@login_required
def api_plantas_por_ubicacion(request, ubicacion_id):
    plantas = Planta.objects.filter(
        ubicacion_id=ubicacion_id,
        activo=True
    ).values('id', 'nombre').order_by('nombre')
    return JsonResponse(list(plantas), safe=False)


@login_required
def api_camaras_por_planta(request, planta_id):
    camaras = Camara.objects.filter(
        planta_id=planta_id,
        activo=True
    ).values('id', 'canal', 'nombre').order_by('canal')
    return JsonResponse(list(camaras), safe=False)

# ============================================================
# GESTION DE USUARIOS (solo ADMIN)
# ============================================================
from django.contrib.auth.models import User
from .models import PerfilUsuario

@admin_required
def usuarios_lista(request):
    """Lista todos los usuarios del sistema."""
    usuarios = User.objects.select_related('perfil').order_by('-date_joined')

    # Estadisticas
    total_usuarios = usuarios.count()
    total_admins = usuarios.filter(perfil__rol='ADMIN').count()
    total_operadores = usuarios.filter(perfil__rol='OPERADOR').count()

    # Busqueda
    q = request.GET.get('q', '').strip()
    if q:
        usuarios = usuarios.filter(
            Q(username__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q) |
            Q(perfil__cargo__icontains=q)
        )

    contexto = {
        'usuarios': usuarios,
        'total_usuarios': total_usuarios,
        'total_admins': total_admins,
        'total_operadores': total_operadores,
        'q': q,
    }
    return render(request, 'usuarios/lista.html', contexto)


@admin_required
def usuario_crear(request):
    """Crear un nuevo usuario con su perfil y rol."""
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        password2 = request.POST.get('password2', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        rol = request.POST.get('rol', 'OPERADOR')
        cargo = request.POST.get('cargo', '').strip()
        telefono = request.POST.get('telefono', '').strip()

        # Validaciones
        errores = []
        if not username:
            errores.append("El nombre de usuario es obligatorio.")
        elif User.objects.filter(username=username).exists():
            errores.append("Ya existe un usuario con ese nombre.")

        if not password:
            errores.append("La contrasena es obligatoria.")
        elif len(password) < 6:
            errores.append("La contrasena debe tener al menos 6 caracteres.")
        elif password != password2:
            errores.append("Las contrasenas no coinciden.")

        if rol not in ['ADMIN', 'OPERADOR', 'CONSULTOR']:
            errores.append("Rol invalido.")

        if errores:
            for e in errores:
                messages.error(request, e)
            return render(request, 'usuarios/form.html', {
                'es_nuevo': True,
                'datos': request.POST,
            })

        # Crear el usuario
        user = User.objects.create_user(
            username=username,
            password=password,
            first_name=first_name,
            last_name=last_name,
            email=email,
        )
        # Si es ADMIN, lo hacemos staff también para que pueda entrar a /admin/
        if rol == 'ADMIN':
            user.is_staff = True
            user.save()

        # Actualizar perfil (creado por el signal)
        perfil = user.perfil
        perfil.rol = rol
        perfil.cargo = cargo
        perfil.telefono = telefono
        perfil.save()

        registrar_auditoria(request, 'CREAR_USUARIO', f'Creo usuario {username} con rol {rol}')
        messages.success(request, f"Usuario '{username}' creado correctamente con rol {perfil.get_rol_display()}.")
        return redirect('usuarios_lista')

    return render(request, 'usuarios/form.html', {'es_nuevo': True})


@admin_required
def usuario_editar(request, pk):
    """Editar usuario existente."""
    usuario = get_object_or_404(User, pk=pk)

    if request.method == 'POST':
        usuario.first_name = request.POST.get('first_name', '').strip()
        usuario.last_name = request.POST.get('last_name', '').strip()
        usuario.email = request.POST.get('email', '').strip()
        usuario.is_active = request.POST.get('is_active') == 'on'

        # Si dio contrasena nueva, la cambiamos
        password = request.POST.get('password', '').strip()
        password2 = request.POST.get('password2', '').strip()
        if password:
            if len(password) < 6:
                messages.error(request, "La contrasena debe tener al menos 6 caracteres.")
                return redirect('usuario_editar', pk=pk)
            if password != password2:
                messages.error(request, "Las contrasenas no coinciden.")
                return redirect('usuario_editar', pk=pk)
            usuario.set_password(password)

        # Rol y perfil
        rol = request.POST.get('rol', 'OPERADOR')

        # Proteccion: no permitir que un admin se quite su propio rol si es el único admin
        if usuario == request.user and rol != 'ADMIN':
            total_admins = PerfilUsuario.objects.filter(rol='ADMIN').count()
            if total_admins <= 1:
                messages.error(request, "No puedes quitarte el rol de Admin: eres el unico administrador del sistema.")
                return redirect('usuario_editar', pk=pk)

        # Si es ADMIN, asegurar is_staff
        usuario.is_staff = (rol == 'ADMIN')
        usuario.save()

        perfil = usuario.perfil
        perfil.rol = rol
        perfil.cargo = request.POST.get('cargo', '').strip()
        perfil.telefono = request.POST.get('telefono', '').strip()
        perfil.save()

        registrar_auditoria(request, 'EDITAR_USUARIO', f'Edito usuario {usuario.username}')
        messages.success(request, f"Usuario '{usuario.username}' actualizado correctamente.")
        return redirect('usuarios_lista')

    return render(request, 'usuarios/form.html', {
        'es_nuevo': False,
        'usuario_editar': usuario,
    })


@admin_required
def usuario_eliminar(request, pk):
    """Eliminar un usuario."""
    usuario = get_object_or_404(User, pk=pk)

    # Proteccion: no eliminarse a si mismo
    if usuario == request.user:
        messages.error(request, "No puedes eliminar tu propia cuenta.")
        return redirect('usuarios_lista')

    # Proteccion: no eliminar al último admin
    if usuario.perfil.es_admin:
        total_admins = PerfilUsuario.objects.filter(rol='ADMIN').count()
        if total_admins <= 1:
            messages.error(request, "No puedes eliminar al unico administrador del sistema.")
            return redirect('usuarios_lista')

    if request.method == 'POST':
        username = usuario.username
        usuario.delete()
        registrar_auditoria(request, 'ELIMINAR_USUARIO', f'Elimino usuario {username}')
        messages.success(request, f"Usuario '{username}' eliminado correctamente.")
        return redirect('usuarios_lista')

    return render(request, 'usuarios/eliminar.html', {'usuario_obj': usuario})

# ============================================================
# DASHBOARD ADMIN (ADMIN y CONSULTOR)
# ============================================================
@admin_o_consultor_required
def dashboard_admin(request):
    """Dashboard ejecutivo con metricas avanzadas y graficas."""
    from collections import defaultdict
    from django.db.models import Count, Avg, Q, F, Sum
    from datetime import timedelta

    hoy = timezone.localdate()
    hace_30_dias = hoy - timedelta(days=30)
    hace_60_dias = hoy - timedelta(days=60)
    hace_90_dias = hoy - timedelta(days=90)

    # ===== KPIs EJECUTIVOS =====
    total_camaras = Camara.objects.filter(activo=True).count()
    total_ubicaciones = Ubicacion.objects.filter(activo=True).count()
    total_plantas = Planta.objects.filter(activo=True).count()
    total_operadores = User.objects.filter(perfil__rol='OPERADOR', is_active=True).count()

    # Novedades del mes actual
    novedades_mes = Novedad.objects.filter(fecha__gte=hace_30_dias)
    total_novedades_mes = novedades_mes.count()
    total_resueltas_mes = novedades_mes.filter(hora_restablecimiento__isnull=False).count()
    total_activas = Novedad.objects.filter(hora_restablecimiento__isnull=True).count()

    # Tasa de resolucion
    tasa_resolucion = round((total_resueltas_mes / total_novedades_mes * 100), 1) if total_novedades_mes else 0

    # Comparativa con mes anterior
    novedades_mes_anterior = Novedad.objects.filter(
        fecha__gte=hace_60_dias,
        fecha__lt=hace_30_dias
    ).count()
    if novedades_mes_anterior > 0:
        variacion_mes = round(((total_novedades_mes - novedades_mes_anterior) / novedades_mes_anterior * 100), 1)
    else:
        variacion_mes = 0

    # Camaras unicas afectadas en el mes
    camaras_afectadas_mes_ids = set(novedades_mes.values_list('camaras__id', flat=True))
    camaras_afectadas_mes_ids.discard(None)
    total_camaras_afectadas_mes = len(camaras_afectadas_mes_ids)
    cobertura_afectada = round((total_camaras_afectadas_mes / total_camaras * 100), 1) if total_camaras else 0

    # Tiempo promedio de resolucion (mes)
    avg_dur = novedades_mes.filter(
        hora_restablecimiento__isnull=False,
        duracion__isnull=False
    ).aggregate(avg=Avg('duracion'))['avg']
    if avg_dur:
        seg = int(avg_dur.total_seconds())
        h = seg // 3600
        m = (seg % 3600) // 60
        avg_resolucion_str = f"{h}h {m:02d}m"
    else:
        avg_resolucion_str = "—"

    # ===== SERIE 30 DIAS (grafica de linea) =====
    novedades_por_dia = (
        Novedad.objects
        .filter(fecha__gte=hace_30_dias)
        .values('fecha')
        .annotate(total=Count('id'))
        .order_by('fecha')
    )
    mapa_dia = {item['fecha']: item['total'] for item in novedades_por_dia}

    serie_30dias = []
    for i in range(30):
        d = hace_30_dias + timedelta(days=i)
        serie_30dias.append({
            'fecha': d.strftime('%d/%m'),
            'fecha_full': d.strftime('%Y-%m-%d'),
            'total': mapa_dia.get(d, 0),
        })

    # ===== DISTRIBUCION POR CATEGORIA (torta) =====
    distribucion = (
        novedades_mes
        .values('categoria')
        .annotate(total=Count('id'))
        .order_by('-total')
    )
    categorias_dict = dict(Novedad.CATEGORIA_CHOICES)
    total_dist = sum(d['total'] for d in distribucion) or 1
    distribucion_grafica = []
    colores_cat = {'ENERGIA': '#F59E0B', 'INTERNET': '#3B82F6', 'SISTEMAS': '#8B5CF6'}
    for d in distribucion:
        distribucion_grafica.append({
            'codigo': d['categoria'],
            'nombre': categorias_dict.get(d['categoria'], d['categoria']),
            'total': d['total'],
            'porcentaje': round(d['total'] / total_dist * 100, 1),
            'color': colores_cat.get(d['categoria'], '#64748B'),
        })

    # ===== TOP 10 PLANTAS (barra horizontal) =====
    top_plantas = list(
        novedades_mes
        .filter(planta__isnull=False)
        .values('planta__id', 'planta__nombre', 'planta__ubicacion__nombre')
        .annotate(total=Count('id'))
        .order_by('-total')[:10]
    )
    max_planta = max((p['total'] for p in top_plantas), default=1) or 1

    # ===== MAPA DE CALOR (dia semana x hora) =====
    matriz_calor = [[0 for _ in range(24)] for _ in range(7)]
    for n in novedades_mes.exclude(hora_falla__isnull=True):
        dia_semana = n.fecha.weekday()  # 0=lunes
        hora = n.hora_falla.hour
        matriz_calor[dia_semana][hora] += 1
    max_calor = max((c for fila in matriz_calor for c in fila), default=1) or 1

    dias_semana = ['Lun', 'Mar', 'Mie', 'Jue', 'Vie', 'Sab', 'Dom']
    heatmap_data = []
    for d, fila in enumerate(matriz_calor):
        for h, valor in enumerate(fila):
            intensidad = round((valor / max_calor) * 100, 0) if valor > 0 else 0
            heatmap_data.append({
                'dia': dias_semana[d],
                'hora': h,
                'valor': valor,
                'intensidad': int(intensidad),
            })

    # ===== RANKING DE OPERADORES =====
    operadores_qs = (
        novedades_mes
        .exclude(reportado_por__isnull=True)
        .exclude(reportado_por='')
        .values('reportado_por')
        .annotate(
            total_reportadas=Count('id'),
            total_resueltas=Count('id', filter=Q(hora_restablecimiento__isnull=False))
        )
        .order_by('-total_reportadas')[:10]
    )
    ranking_operadores = []
    for op in operadores_qs:
        ranking_operadores.append({
            'nombre': op['reportado_por'],
            'reportadas': op['total_reportadas'],
            'resueltas': op['total_resueltas'],
            'efectividad': round((op['total_resueltas'] / op['total_reportadas'] * 100), 0) if op['total_reportadas'] else 0,
        })

    # ===== DURACION PROMEDIO POR CATEGORIA =====
    duracion_por_cat = []
    for cod, nombre in Novedad.CATEGORIA_CHOICES:
        avg = novedades_mes.filter(
            categoria=cod,
            hora_restablecimiento__isnull=False,
            duracion__isnull=False
        ).aggregate(avg=Avg('duracion'))['avg']
        if avg:
            seg = int(avg.total_seconds())
            h = seg // 3600
            m = (seg % 3600) // 60
            duracion_por_cat.append({
                'codigo': cod,
                'nombre': nombre,
                'duracion': f"{h}h {m:02d}m",
                'minutos': h * 60 + m,
                'color': colores_cat.get(cod, '#64748B'),
            })
        else:
            duracion_por_cat.append({
                'codigo': cod,
                'nombre': nombre,
                'duracion': '—',
                'minutos': 0,
                'color': colores_cat.get(cod, '#64748B'),
            })
    max_min_cat = max((d['minutos'] for d in duracion_por_cat), default=1) or 1

    # ===== ALERTAS CRITICAS: novedades activas hace mas de 3 dias =====
    hace_3_dias = timezone.localtime() - timedelta(days=3)
    alertas_criticas = (
        Novedad.objects
        .filter(hora_restablecimiento__isnull=True)
        .filter(fecha__lt=hace_3_dias.date())
        .select_related('planta__ubicacion')
        .prefetch_related('camaras')
        .order_by('fecha')[:5]
    )

    contexto = {
        # KPIs
        'total_camaras': total_camaras,
        'total_ubicaciones': total_ubicaciones,
        'total_plantas': total_plantas,
        'total_operadores': total_operadores,
        'total_novedades_mes': total_novedades_mes,
        'total_resueltas_mes': total_resueltas_mes,
        'total_activas': total_activas,
        'tasa_resolucion': tasa_resolucion,
        'variacion_mes': variacion_mes,
        'total_camaras_afectadas_mes': total_camaras_afectadas_mes,
        'cobertura_afectada': cobertura_afectada,
        'avg_resolucion_str': avg_resolucion_str,
        # Graficas
        'serie_30dias': serie_30dias,
        'distribucion_grafica': distribucion_grafica,
        'top_plantas': top_plantas,
        'max_planta': max_planta,
        'heatmap_data': heatmap_data,
        'dias_semana': dias_semana,
        'horas_rango': list(range(24)),
        'ranking_operadores': ranking_operadores,
        'duracion_por_cat': duracion_por_cat,
        'max_min_cat': max_min_cat,
        'alertas_criticas': alertas_criticas,
    }
    return render(request, 'dashboard_admin.html', contexto)

# ============================================================
# REPORTES EXPORTABLES (ADMIN y CONSULTOR)
# ============================================================
from datetime import datetime

def _get_rango_fechas(request):
    """Lee fecha_inicio y fecha_fin del request, con defaults."""
    hoy = timezone.localdate()
    primer_dia_mes = hoy.replace(day=1)

    fi_str = request.GET.get('fecha_inicio', '')
    ff_str = request.GET.get('fecha_fin', '')

    try:
        fecha_inicio = datetime.strptime(fi_str, '%Y-%m-%d').date() if fi_str else primer_dia_mes
    except ValueError:
        fecha_inicio = primer_dia_mes
    try:
        fecha_fin = datetime.strptime(ff_str, '%Y-%m-%d').date() if ff_str else hoy
    except ValueError:
        fecha_fin = hoy

    return fecha_inicio, fecha_fin


def _novedades_del_rango(fecha_inicio, fecha_fin):
    """Devuelve las novedades del rango ordenadas por fecha."""
    return (
        Novedad.objects
        .filter(fecha__gte=fecha_inicio, fecha__lte=fecha_fin)
        .select_related('planta__ubicacion')
        .prefetch_related('camaras')
        .order_by('fecha', 'hora_falla')
    )

@admin_o_consultor_required
def reporte_excel(request):
    """Genera un Excel con las novedades del rango de fechas."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    fecha_inicio, fecha_fin = _get_rango_fechas(request)
    novedades = _novedades_del_rango(fecha_inicio, fecha_fin)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Novedades"

    header_fill = PatternFill(start_color="A01818", end_color="A01818", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    title_font = Font(bold=True, size=16, color="A01818")
    sub_font = Font(size=10, color="666666")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="DDDDDD")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.merge_cells('A1:J1')
    ws['A1'] = "REPORTE DE NOVEDADES - SEGURIDAD CORPORATIVA"
    ws['A1'].font = title_font
    ws['A1'].alignment = center

    ws.merge_cells('A2:J2')
    ws['A2'] = f"Periodo: {fecha_inicio.strftime('%d/%m/%Y')} al {fecha_fin.strftime('%d/%m/%Y')}  |  Generado: {timezone.localtime().strftime('%d/%m/%Y %H:%M')}  |  Total: {novedades.count()} novedades"
    ws['A2'].font = sub_font
    ws['A2'].alignment = center

    headers = ['# Nov', 'Fecha', 'Ubicacion', 'Planta', 'Categoria', 'Subcategoria',
               'Canal', 'Nombre Camara', 'Hora Falla', 'Hora Rest.', 'Estado']
    fila_header = 4
    for col, h in enumerate(headers, start=1):
        celda = ws.cell(row=fila_header, column=col, value=h)
        celda.fill = header_fill
        celda.font = header_font
        celda.alignment = center
        celda.border = border
    cat_dict = dict(Novedad.CATEGORIA_CHOICES)
    fila = fila_header + 1
    for i, n in enumerate(novedades, start=1):
        cam_estados = list(n.camaras_estado.select_related('camara__planta__ubicacion').all().order_by('camara__canal'))
        if not cam_estados:
            # Novedad sin camaras (raro pero por si acaso)
            valores = [
                i,
                n.fecha.strftime('%d/%m/%Y'),
                n.planta.ubicacion.nombre if n.planta else '-',
                n.planta.nombre if n.planta else '-',
                cat_dict.get(n.categoria, n.categoria),
                n.get_subcategoria_display() if hasattr(n, 'get_subcategoria_display') else (n.subcategoria or '-'),
                '-', '-',
                n.hora_falla.strftime('%H:%M') if n.hora_falla else '-',
                n.hora_restablecimiento.strftime('%H:%M') if n.hora_restablecimiento else '-',
                "Resuelta" if n.hora_restablecimiento else "Activa",
            ]
            for col, val in enumerate(valores, start=1):
                celda = ws.cell(row=fila, column=col, value=val)
                celda.border = border
                celda.alignment = center if col in (1, 2, 7, 9, 10, 11) else left
            fila += 1
        else:
            for nc in cam_estados:
                cam = nc.camara
                estado_cam = "Restablecida" if nc.hora_restablecimiento else "Caida"
                hora_rest_cam = nc.hora_restablecimiento.strftime('%H:%M') if nc.hora_restablecimiento else '-'
                valores = [
                    i,
                    n.fecha.strftime('%d/%m/%Y'),
                    cam.planta.ubicacion.nombre if cam.planta and cam.planta.ubicacion_id else (n.planta.ubicacion.nombre if n.planta else '-'),
                    cam.planta.nombre if cam.planta else (n.planta.nombre if n.planta else '-'),
                    cat_dict.get(n.categoria, n.categoria),
                    n.get_subcategoria_display() if hasattr(n, 'get_subcategoria_display') else (n.subcategoria or '-'),
                    cam.canal or '-',
                    cam.nombre,
                    n.hora_falla.strftime('%H:%M') if n.hora_falla else '-',
                    hora_rest_cam,
                    estado_cam,
                ]
                for col, val in enumerate(valores, start=1):
                    celda = ws.cell(row=fila, column=col, value=val)
                    celda.border = border
                    celda.alignment = center if col in (1, 2, 7, 9, 10, 11) else left
                fila += 1
    anchos = [7, 12, 16, 22, 14, 22, 12, 35, 11, 11, 14]

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    nombre_archivo = f"Reporte_Novedades_{fecha_inicio.strftime('%Y%m%d')}_{fecha_fin.strftime('%Y%m%d')}.xlsx"
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    wb.save(response)
    return response


@admin_o_consultor_required
def reporte_pdf(request):
    """Genera un PDF con las novedades del rango de fechas."""
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    import io

    fecha_inicio, fecha_fin = _get_rango_fechas(request)
    novedades = _novedades_del_rango(fecha_inicio, fecha_fin)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(letter),
        topMargin=1.5*cm, bottomMargin=1.5*cm,
        leftMargin=1*cm, rightMargin=1*cm
    )

    styles = getSampleStyleSheet()
    titulo_style = ParagraphStyle('Titulo', parent=styles['Title'], fontSize=16, textColor=colors.HexColor('#A01818'))
    sub_style = ParagraphStyle('Sub', parent=styles['Normal'], fontSize=9, textColor=colors.HexColor('#666666'))
    cell_style = ParagraphStyle('Cell', parent=styles['Normal'], fontSize=7, leading=9)

    elementos = []
    elementos.append(Paragraph("REPORTE DE NOVEDADES - SEGURIDAD CORPORATIVA", titulo_style))
    elementos.append(Spacer(1, 0.2*cm))
    elementos.append(Paragraph(
        f"Periodo: {fecha_inicio.strftime('%d/%m/%Y')} al {fecha_fin.strftime('%d/%m/%Y')} &nbsp;|&nbsp; "
        f"Generado: {timezone.localtime().strftime('%d/%m/%Y %H:%M')} &nbsp;|&nbsp; "
        f"Total: {novedades.count()} novedades",
        sub_style
    ))
    elementos.append(Spacer(1, 0.5*cm))

    cat_dict = dict(Novedad.CATEGORIA_CHOICES)
    data = [['# Nov', 'Fecha', 'Ubicacion', 'Planta', 'Categoria', 'Canal', 'Camara', 'Falla', 'Rest.', 'Estado']]
    for i, n in enumerate(novedades, start=1):
        cam_estados = list(n.camaras_estado.select_related('camara__planta__ubicacion').all().order_by('camara__canal'))
        if not cam_estados:
            data.append([
                str(i),
                n.fecha.strftime('%d/%m/%y'),
                Paragraph(n.planta.ubicacion.nombre if n.planta else '-', cell_style),
                Paragraph(n.planta.nombre if n.planta else '-', cell_style),
                cat_dict.get(n.categoria, n.categoria),
                '-',
                Paragraph('-', cell_style),
                n.hora_falla.strftime('%H:%M') if n.hora_falla else '-',
                n.hora_restablecimiento.strftime('%H:%M') if n.hora_restablecimiento else '-',
                "Resuelta" if n.hora_restablecimiento else "Activa",
            ])
        else:
            for nc in cam_estados:
                cam = nc.camara
                estado_cam = "OK" if nc.hora_restablecimiento else "CAIDA"
                hora_rest_cam = nc.hora_restablecimiento.strftime('%H:%M') if nc.hora_restablecimiento else '-'
                data.append([
                    str(i),
                    n.fecha.strftime('%d/%m/%y'),
                    Paragraph(cam.planta.ubicacion.nombre if cam.planta and cam.planta.ubicacion_id else (n.planta.ubicacion.nombre if n.planta else '-'), cell_style),
                    Paragraph(cam.planta.nombre if cam.planta else (n.planta.nombre if n.planta else '-'), cell_style),
                    cat_dict.get(n.categoria, n.categoria),
                    cam.canal or '-',
                    Paragraph(cam.nombre, cell_style),
                    n.hora_falla.strftime('%H:%M') if n.hora_falla else '-',
                    hora_rest_cam,
                    estado_cam,
                ])
  
    if novedades.count() == 0:
        data.append(['', '', '', 'Sin novedades en este periodo', '', '', '', '', '', ''])
    tabla = Table(data, colWidths=[1*cm, 1.5*cm, 2.5*cm, 3*cm, 2*cm, 1.5*cm, 5*cm, 1.3*cm, 1.3*cm, 1.5*cm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#A01818')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('FONTSIZE', (0, 1), (-1, -1), 7),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DDDDDD')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#FAFAFA')]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)

    response = HttpResponse(buffer, content_type='application/pdf')
    nombre_archivo = f"Reporte_Novedades_{fecha_inicio.strftime('%Y%m%d')}_{fecha_fin.strftime('%Y%m%d')}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{nombre_archivo}"'
    return response

# ============================================================
# BITACORA DE MOVIMIENTOS (ADMIN y CONSULTOR)
# ============================================================
@admin_o_consultor_required
def bitacora(request):
    """Muestra el registro de auditoria de todos los movimientos."""
    from Coorporativa.models import RegistroAuditoria
    from django.core.paginator import Paginator

    registros = RegistroAuditoria.objects.select_related('usuario').all()

    accion = request.GET.get('accion', '')
    usuario_q = request.GET.get('usuario', '')
    fecha = request.GET.get('fecha', '')

    if accion:
        registros = registros.filter(accion=accion)
    if usuario_q:
        registros = registros.filter(username_texto__icontains=usuario_q)
    if fecha:
        registros = registros.filter(fecha_hora__date=fecha)

    hoy = timezone.localdate()
    total_hoy = RegistroAuditoria.objects.filter(fecha_hora__date=hoy).count()
    total_logins_hoy = RegistroAuditoria.objects.filter(fecha_hora__date=hoy, accion='LOGIN').count()
    total_novedades_hoy = RegistroAuditoria.objects.filter(fecha_hora__date=hoy, accion='CREAR_NOVEDAD').count()

    paginator = Paginator(registros, 30)
    page = request.GET.get('page', 1)
    registros_pag = paginator.get_page(page)

    contexto = {
        'registros': registros_pag,
        'acciones': RegistroAuditoria.ACCION_CHOICES,
        'accion_sel': accion,
        'usuario_q': usuario_q,
        'fecha_sel': fecha,
        'total_hoy': total_hoy,
        'total_logins_hoy': total_logins_hoy,
        'total_novedades_hoy': total_novedades_hoy,
        'total_registros': RegistroAuditoria.objects.count(),
    }
    return render(request, 'bitacora.html', contexto)

    # ============================================================
# GESTION DE CAMARAS (solo ADMIN)
# ============================================================
@admin_required
def camara_gestion(request):
    """Lista todas las camaras con filtros para gestionarlas."""
    from django.core.paginator import Paginator
    qs = Camara.objects.select_related('planta__ubicacion').order_by( 
        'planta__ubicacion__nombre', 'planta__nombre', 'id'
        )

    # Filtros
    filtro_ubicacion = request.GET.get('ubicacion', '')
    filtro_planta = request.GET.get('planta', '')
    filtro_estado = request.GET.get('estado', '')
    filtro_busqueda = request.GET.get('q', '').strip()

    if filtro_ubicacion:
        qs = qs.filter(planta__ubicacion_id=filtro_ubicacion)
    if filtro_planta:
        qs = qs.filter(planta_id=filtro_planta)
    if filtro_estado == 'activa':
        qs = qs.filter(activo=True)
    elif filtro_estado == 'inactiva':
        qs = qs.filter(activo=False)
    if filtro_busqueda:
        qs = qs.filter(
            Q(canal__icontains=filtro_busqueda) |
            Q(nombre__icontains=filtro_busqueda) |
            Q(planta__nombre__icontains=filtro_busqueda)
        )

    # KPIs
    total_camaras = Camara.objects.count()
    total_activas = Camara.objects.filter(activo=True).count()
    total_inactivas = total_camaras - total_activas

    # Paginacion
    paginator = Paginator(qs, 15)
    page = request.GET.get('page', 1)
    camaras_pag = paginator.get_page(page)

    # Para los selects
    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    if filtro_ubicacion:
        plantas = plantas.filter(ubicacion_id=filtro_ubicacion)

    contexto = {
        'camaras': camaras_pag,
        'total_camaras': total_camaras,
        'total_activas': total_activas,
        'total_inactivas': total_inactivas,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
        'tipos': Camara.TIPO_CHOICES,
        'filtros': {
            'ubicacion': filtro_ubicacion,
            'planta': filtro_planta,
            'estado': filtro_estado,
            'q': filtro_busqueda,
        },
        'hay_filtros': any([filtro_ubicacion, filtro_planta, filtro_estado, filtro_busqueda]),
    }
    return render(request, 'camaras/gestion.html', contexto)


@admin_required
def camara_crear(request):
    """Crear una camara individual."""
    if request.method == 'POST':
        planta_id = request.POST.get('planta', '')
        canal = request.POST.get('canal', '').strip()
        nombre = request.POST.get('nombre', '').strip()
        tipo = request.POST.get('tipo', 'FIJA')
        observaciones = request.POST.get('observaciones', '').strip()

        errores = []
        if not planta_id:
            errores.append("Debes seleccionar una planta.")
        if tipo not in dict(Camara.TIPO_CHOICES):
            tipo = 'FIJA'

        if errores:
            for e in errores:
                messages.error(request, e)
        else:
            planta = get_object_or_404(Planta, pk=planta_id)
            Camara.objects.create(
                planta=planta,
                canal=canal,
                nombre=nombre,
                tipo=tipo,
                observaciones=observaciones,
                activo=True,
            )
            registrar_auditoria(request, 'OTRO', f'Creo camara {canal} - {nombre} en {planta.nombre}')
            messages.success(request, f"Camara '{canal} - {nombre}' creada correctamente.")
            return redirect('camara_gestion')

    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    contexto = {
        'es_nuevo': True,
        'ubicaciones': ubicaciones,
        'tipos': Camara.TIPO_CHOICES,
    }
    return render(request, 'camaras/form.html', contexto)


@admin_required
def camara_editar(request, pk):
    """Editar una camara existente."""
    camara = get_object_or_404(Camara.objects.select_related('planta__ubicacion'), pk=pk)

    if request.method == 'POST':
        planta_id = request.POST.get('planta', '')
        canal = request.POST.get('canal', '').strip()
        nombre = request.POST.get('nombre', '').strip()
        tipo = request.POST.get('tipo', 'FIJA')
        observaciones = request.POST.get('observaciones', '').strip()

        errores = []
        if not planta_id:
            errores.append("Debes seleccionar una planta.")
        if not nombre:
            errores.append("El nombre es obligatorio.")
        if tipo not in dict(Camara.TIPO_CHOICES):
            tipo = 'FIJA'

        if errores:
            for e in errores:
                messages.error(request, e)
        else:
            planta = get_object_or_404(Planta, pk=planta_id)
            camara.planta = planta
            camara.canal = canal
            camara.nombre = nombre
            camara.tipo = tipo
            camara.observaciones = observaciones
            camara.save()
            registrar_auditoria(request, 'OTRO', f'Edito camara #{camara.id} ({canal} - {nombre})')
            messages.success(request, f"Camara '{canal} - {nombre}' actualizada correctamente.")
            return redirect('camara_gestion')

    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    contexto = {
        'es_nuevo': False,
        'camara': camara,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
        'tipos': Camara.TIPO_CHOICES,
    }
    return render(request, 'camaras/form.html', contexto)


@admin_required
def camara_toggle(request, pk):
    """Activa o desactiva una camara."""
    camara = get_object_or_404(Camara, pk=pk)
    if request.method == 'POST':
        camara.activo = not camara.activo
        camara.save()
        estado = "activada" if camara.activo else "desactivada"
        registrar_auditoria(request, 'OTRO', f'Camara #{camara.id} ({camara.canal}) {estado}')
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'ok': True,
                'activo': camara.activo,
                'total_activas': Camara.objects.filter(activo=True).count(),
                'total_inactivas': Camara.objects.filter(activo=False).count(),
                'message': f"Camara '{camara.canal} - {camara.nombre}' {estado}.",
            })
        messages.success(request, f"Camara '{camara.canal} - {camara.nombre}' {estado}.")
    return redirect('camara_gestion')


@admin_required
def camara_eliminar(request, pk):
    """Elimina una camara definitivamente (con confirmacion)."""
    camara = get_object_or_404(Camara.objects.select_related('planta__ubicacion'), pk=pk)

    if request.method == 'POST':
        info = f"{camara.canal} - {camara.nombre}"
        camara.delete()
        registrar_auditoria(request, 'OTRO', f'Elimino camara {info}')
        messages.success(request, f"Camara '{info}' eliminada definitivamente.")
        return redirect('camara_gestion')

    return render(request, 'camaras/eliminar.html', {'camara': camara})


@admin_required
def camara_accion_masiva(request):
    """Aplica acciones masivas (activar, desactivar, eliminar) a camaras seleccionadas."""
    if request.method != 'POST':
        return redirect('camara_gestion')

    ids = request.POST.getlist('camaras_ids')
    accion = request.POST.get('accion', '').strip()
    qs = Camara.objects.filter(id__in=ids)
    total = qs.count()

    if total == 0:
        messages.warning(request, "No seleccionaste ninguna camara.")
        return redirect('camara_gestion')

    if accion == 'activar':
        qs.update(activo=True)
        registrar_auditoria(request, 'OTRO', f'Activacion masiva de {total} camara(s)')
        messages.success(request, f"{total} camara{'s' if total != 1 else ''} activada{'s' if total != 1 else ''}.")
    elif accion == 'desactivar':
        qs.update(activo=False)
        registrar_auditoria(request, 'OTRO', f'Desactivacion masiva de {total} camara(s)')
        messages.success(request, f"{total} camara{'s' if total != 1 else ''} desactivada{'s' if total != 1 else ''}.")
    elif accion == 'eliminar':
        qs.delete()
        registrar_auditoria(request, 'OTRO', f'Eliminacion masiva de {total} camara(s)')
        messages.success(request, f"{total} camara{'s' if total != 1 else ''} eliminada{'s' if total != 1 else ''} definitivamente.")
    else:
        messages.error(request, "Accion masiva no valida.")

    return redirect('camara_gestion')


@admin_required
def camara_carga_masiva(request):
    """Carga masiva de camaras desde un archivo Excel."""
    if request.method == 'POST':
        archivo = request.FILES.get('archivo')
        if not archivo:
            messages.error(request, "Debes seleccionar un archivo Excel.")
            return redirect('camara_carga_masiva')

        if not archivo.name.endswith(('.xlsx', '.xls')):
            messages.error(request, "El archivo debe ser Excel (.xlsx o .xls).")
            return redirect('camara_carga_masiva')

        try:
            import openpyxl
            wb = openpyxl.load_workbook(archivo, data_only=True)
            ws = wb.active

            creadas = 0
            actualizadas = 0
            errores_filas = []
            tipos_validos = dict(Camara.TIPO_CHOICES)

            # Se espera: Ubicacion | Planta | Canal | Nombre | Tipo (opcional)
            for num_fila, fila in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if not fila or all(c is None for c in fila):
                    continue

                ubicacion_nom = str(fila[0]).strip() if len(fila) > 0 and fila[0] else ''
                planta_nom = str(fila[1]).strip() if len(fila) > 1 and fila[1] else ''
                canal = str(fila[2]).strip() if len(fila) > 2 and fila[2] else ''
                nombre = str(fila[3]).strip() if len(fila) > 3 and fila[3] else ''
                tipo = str(fila[4]).strip().upper() if len(fila) > 4 and fila[4] else 'FIJA'

                if not (ubicacion_nom and planta_nom and nombre):
                    errores_filas.append(f"Fila {num_fila}: faltan datos obligatorios")
                    continue

                if tipo not in tipos_validos:
                    tipo = 'FIJA'

                # Buscar o crear ubicacion
                ubicacion, _ = Ubicacion.objects.get_or_create(nombre=ubicacion_nom)
                # Buscar o crear planta
                planta, _ = Planta.objects.get_or_create(
                    ubicacion=ubicacion,
                    nombre=planta_nom,
                )

                obj, fue_creada = Camara.objects.update_or_create(
                    planta=planta,
                    canal=canal,
                    defaults={
                        'nombre': nombre,
                        'tipo': tipo,
                    }
                )
                if fue_creada:
                    creadas += 1
                else:
                    actualizadas += 1

            registrar_auditoria(request, 'OTRO', f'Carga masiva: {creadas} camaras creadas')

            if creadas > 0 or actualizadas > 0:
                messages.success(request, f"Listo: {creadas} camaras nuevas creadas, {actualizadas} actualizadas (sin duplicar).")
            if errores_filas:
                msg = " | ".join(errores_filas[:5])
                if len(errores_filas) > 5:
                    msg += f" (y {len(errores_filas) - 5} mas)"
                messages.warning(request, f"Algunas filas tuvieron errores: {msg}")
            if creadas == 0 and not errores_filas:
                messages.warning(request, "No se encontraron filas validas en el archivo.")

            return redirect('camara_gestion')

        except Exception as e:
            messages.error(request, f"Error al procesar el archivo: {str(e)}")
            return redirect('camara_carga_masiva')

    return render(request, 'camaras/carga_masiva.html')

# ============================================================
# MANTENIMIENTOS PROGRAMADOS (ADMIN y OPERADOR)
# ============================================================
@admin_o_operador_required
def mantenimiento_lista(request):
    """Lista todos los mantenimientos con filtros."""
    from django.core.paginator import Paginator
    from Coorporativa.models import Mantenimiento

    qs = Mantenimiento.objects.select_related('camara', 'planta__ubicacion', 'ubicacion').all()

    filtro_estado = request.GET.get('estado', '')
    if filtro_estado == 'proximos':
        ids = [m.id for m in qs if m.esta_proximo]
        qs = qs.filter(id__in=ids)
    elif filtro_estado == 'vencidos':
        ids = [m.id for m in qs if m.esta_vencido]
        qs = qs.filter(id__in=ids)
    elif filtro_estado:
        qs = qs.filter(estado=filtro_estado)

    todos = list(Mantenimiento.objects.all())
    total = len(todos)
    total_proximos = sum(1 for m in todos if m.esta_proximo)
    total_vencidos = sum(1 for m in todos if m.esta_vencido)
    total_completados = sum(1 for m in todos if m.estado == 'COMPLETADO')

    paginator = Paginator(qs, 15)
    mantenimientos_pag = paginator.get_page(request.GET.get('page', 1))

    contexto = {
        'mantenimientos': mantenimientos_pag,
        'total': total,
        'total_proximos': total_proximos,
        'total_vencidos': total_vencidos,
        'total_completados': total_completados,
        'filtro_estado': filtro_estado,
    }
    return render(request, 'mantenimientos/lista.html', contexto)


@admin_o_operador_required
def mantenimiento_crear(request):
    """Programar un nuevo mantenimiento."""
    from Coorporativa.models import Mantenimiento

    if request.method == 'POST':
        alcance = request.POST.get('alcance', 'PLANTA')
        camara_id = request.POST.get('camara', '')
        planta_id = request.POST.get('planta', '')
        ubicacion_id = request.POST.get('ubicacion', '')
        fecha = request.POST.get('fecha_mantenimiento', '')
        dias_aviso = request.POST.get('dias_aviso', '7')
        descripcion = request.POST.get('descripcion', '').strip()

        errores = []
        if not fecha:
            errores.append("Debes indicar la fecha del mantenimiento.")
        if alcance == 'CAMARA' and not camara_id:
            errores.append("Debes seleccionar una camara.")
        if alcance == 'PLANTA' and not planta_id:
            errores.append("Debes seleccionar una planta.")
        if alcance == 'UBICACION' and not ubicacion_id:
            errores.append("Debes seleccionar una ubicacion.")

        try:
            dias_aviso = int(dias_aviso)
        except ValueError:
            dias_aviso = 7

        if errores:
            for e in errores:
                messages.error(request, e)
        else:
            m = Mantenimiento(
                alcance=alcance,
                fecha_mantenimiento=fecha,
                dias_aviso=dias_aviso,
                descripcion=descripcion,
                creado_por=request.user.username,
            )
            if alcance == 'CAMARA' and camara_id:
                m.camara = get_object_or_404(Camara, pk=camara_id)
            elif alcance == 'PLANTA' and planta_id:
                m.planta = get_object_or_404(Planta, pk=planta_id)
            elif alcance == 'UBICACION' and ubicacion_id:
                m.ubicacion = get_object_or_404(Ubicacion, pk=ubicacion_id)
            m.save()
            registrar_auditoria(request, 'OTRO', f'Programo mantenimiento {m.get_alcance_display()} para {fecha}')
            messages.success(request, f"Mantenimiento programado para el {fecha}.")
            return redirect('mantenimiento_lista')

    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    contexto = {
        'es_nuevo': True,
        'alcances': Mantenimiento.ALCANCE_CHOICES,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
    }
    return render(request, 'mantenimientos/form.html', contexto)


@admin_o_operador_required
def mantenimiento_completar(request, pk):
    """Marca un mantenimiento como completado y opcionalmente reprograma +3 meses."""
    from Coorporativa.models import Mantenimiento
    m = get_object_or_404(Mantenimiento, pk=pk)

    if request.method == 'POST':
        reprogramar = request.POST.get('reprogramar') == 'on'
        m.estado = 'COMPLETADO'
        m.fecha_completado = timezone.localdate()
        m.save()
        registrar_auditoria(request, 'OTRO', f'Completo mantenimiento #{m.id}')

        nuevo = None
        if reprogramar:
            from dateutil.relativedelta import relativedelta
            try:
                nueva_fecha = m.fecha_mantenimiento + relativedelta(months=3)
            except Exception:
                nueva_fecha = m.fecha_mantenimiento + timedelta(days=90)
            nuevo = Mantenimiento.objects.create(
                alcance=m.alcance,
                camara=m.camara,
                planta=m.planta,
                ubicacion=m.ubicacion,
                fecha_mantenimiento=nueva_fecha,
                dias_aviso=m.dias_aviso,
                descripcion=m.descripcion,
                creado_por=request.user.username,
            )

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            from django.urls import reverse
            from django.utils import formats
            todos = list(Mantenimiento.objects.all())
            nuevo_data = None
            if nuevo:
                nuevo_data = {
                    'id': nuevo.id,
                    'alcance_display': nuevo.get_alcance_display(),
                    'objetivo_texto': nuevo.objetivo_texto,
                    'descripcion': nuevo.descripcion or '',
                    'fecha_display': formats.date_format(nuevo.fecha_mantenimiento, 'd M Y'),
                    'completar_url': reverse('mantenimiento_completar', args=[nuevo.id]),
                    'eliminar_url': reverse('mantenimiento_eliminar', args=[nuevo.id]),
                }
            return JsonResponse({
                'ok': True,
                'nuevo': nuevo_data,
                'message': (
                    f"Completado y reprogramado para el {formats.date_format(nuevo.fecha_mantenimiento, 'd M Y')}."
                    if nuevo else "Mantenimiento marcado como completado."
                ),
                'kpis': {
                    'total': len(todos),
                    'proximos': sum(1 for x in todos if x.esta_proximo),
                    'vencidos': sum(1 for x in todos if x.esta_vencido),
                    'completados': sum(1 for x in todos if x.estado == 'COMPLETADO'),
                },
            })

        messages.success(request, "Mantenimiento marcado como completado.")
        if nuevo:
            messages.info(request, f"Se reprogramo el siguiente mantenimiento para el {nuevo.fecha_mantenimiento.strftime('%d/%m/%Y')}.")

        return redirect('mantenimiento_lista')

    return redirect('mantenimiento_lista')


@admin_o_operador_required
def mantenimiento_eliminar(request, pk):
    """Elimina un mantenimiento."""
    from Coorporativa.models import Mantenimiento
    m = get_object_or_404(Mantenimiento, pk=pk)
    if request.method == 'POST':
        m.delete()
        registrar_auditoria(request, 'OTRO', f'Elimino mantenimiento #{pk}')
        messages.success(request, "Mantenimiento eliminado.")
    return redirect('mantenimiento_lista')



@admin_required
def novedad_rechazar(request, pk):
    """El admin rechaza una novedad pendiente."""
    novedad = get_object_or_404(Novedad, pk=pk)
    if request.method == 'POST':
        novedad.estado_aprobacion = 'RECHAZADA'
        novedad.save()
        registrar_auditoria(request, 'OTRO', f'Rechazo novedad #{novedad.id}')
        messages.warning(request, f"Novedad #{novedad.id:04d} rechazada.")
    return redirect('novedad_detalle', pk=novedad.pk)

    # ============================================================
# REGISTROS DE GRABACION (90 dias por camara)
# ============================================================

@login_required
def grabacion_lista(request):
    """Lista de todas las camaras con su estado de grabacion actual."""
    if request.user.perfil.solo_lectura:
        messages.error(request, "No tienes permiso para ver esta seccion.")
        return redirect('home')
    
    from Coorporativa.models import RegistroGrabacion
    
    # Filtros
    filtro_ubicacion = request.GET.get('ubicacion', '')
    filtro_planta = request.GET.get('planta', '')
    filtro_estado = request.GET.get('estado', '')
    filtro_busqueda = request.GET.get('q', '').strip()
    
    qs = Camara.objects.filter(activo=True).select_related('planta__ubicacion')
    
    if filtro_ubicacion:
        qs = qs.filter(planta__ubicacion_id=filtro_ubicacion)
    if filtro_planta:
        qs = qs.filter(planta_id=filtro_planta)
    if filtro_busqueda:
        qs = qs.filter(
            Q(canal__icontains=filtro_busqueda) |
            Q(nombre__icontains=filtro_busqueda) |
            Q(planta__nombre__icontains=filtro_busqueda)
        )
    
    from django.core.paginator import Paginator
    camaras = list(qs.order_by('planta__ubicacion__nombre', 'planta__nombre', 'canal'))
    activos_map = {}
    if camaras:
        registros_activos = (
            RegistroGrabacion.objects
            .filter(camara_id__in=[c.id for c in camaras], activo=True)
            .select_related('usuario_registro')
            .order_by('-id')
        )
        for reg in registros_activos:
            if reg.camara_id not in activos_map:
                activos_map[reg.camara_id] = reg

    camaras_con_estado = []
    for cam in camaras:
        registro_activo = activos_map.get(cam.id)

        estado = 'sin_registro'
        if registro_activo:
            estado = registro_activo.estado_visual

        if filtro_estado and estado != filtro_estado:
            continue

        camaras_con_estado.append({
            'camara': cam,
            'registro': registro_activo,
            'estado': estado,
        })

    total = len(camaras_con_estado)
    con_registro = sum(1 for c in camaras_con_estado if c['registro'])
    sin_registro = total - con_registro
    por_vencer = sum(1 for c in camaras_con_estado if c['estado'] == 'por_vencer')
    vencidos = sum(1 for c in camaras_con_estado if c['estado'] == 'vencido')

    paginator = Paginator(camaras_con_estado, 15)
    camaras_pag = paginator.get_page(request.GET.get('page', 1))

    ubicaciones = Ubicacion.objects.filter(activo=True).order_by('nombre')
    plantas = Planta.objects.filter(activo=True).select_related('ubicacion').order_by('ubicacion__nombre', 'nombre')
    if filtro_ubicacion:
        plantas = plantas.filter(ubicacion_id=filtro_ubicacion)

    contexto = {
        'camaras_con_estado': camaras_pag,
        'total': total,
        'con_registro': con_registro,
        'sin_registro': sin_registro,
        'por_vencer': por_vencer,
        'vencidos': vencidos,
        'ubicaciones': ubicaciones,
        'plantas': plantas,
        'filtros': {
            'ubicacion': filtro_ubicacion,
            'planta': filtro_planta,
            'estado': filtro_estado,
            'q': filtro_busqueda,
        },
    }
    return render(request, 'grabacion_lista.html', contexto)


@login_required
def grabacion_detalle(request, camara_id):
    """Detalle de una camara con su historial de registros de grabacion."""
    if request.user.perfil.solo_lectura:
        messages.error(request, "No tienes permiso para ver esta seccion.")
        return redirect('home')
    
    from Coorporativa.models import RegistroGrabacion
    
    camara = get_object_or_404(Camara.objects.select_related('planta__ubicacion'), pk=camara_id)
    
    registro_activo = RegistroGrabacion.objects.filter(
        camara=camara,
        activo=True
    ).select_related('usuario_registro').first()
    
    historial = RegistroGrabacion.objects.filter(
        camara=camara,
        activo=False
    ).select_related('usuario_registro').order_by('-fecha_creacion')
    
    contexto = {
        'camara': camara,
        'registro_activo': registro_activo,
        'historial': historial,
    }
    return render(request, 'grabacion_detalle.html', contexto)


@login_required
def grabacion_iniciar(request, camara_id):
    """Iniciar un nuevo registro de grabacion para una camara."""
    if request.user.perfil.solo_lectura:
        messages.error(request, "No tienes permiso para iniciar registros.")
        return redirect('home')
    
    from Coorporativa.models import RegistroGrabacion
    
    camara = get_object_or_404(Camara, pk=camara_id)
    
    # Verificar que no haya un registro activo
    if RegistroGrabacion.objects.filter(camara=camara, activo=True).exists():
        messages.error(request, "Esta camara ya tiene un registro activo. Cierralo antes de iniciar uno nuevo.")
        return redirect('grabacion_detalle', camara_id=camara.id)
    
    if request.method == 'POST':
        fecha_inicio_str = request.POST.get('fecha_inicio', '').strip()
        observaciones = request.POST.get('observaciones', '').strip()
        
        if not fecha_inicio_str:
            messages.error(request, "Debes especificar la fecha de inicio.")
            return redirect('grabacion_iniciar', camara_id=camara.id)
        
        try:
            from datetime import datetime
            fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
        except ValueError:
            messages.error(request, "Formato de fecha invalido.")
            return redirect('grabacion_iniciar', camara_id=camara.id)
        
        registro = RegistroGrabacion.objects.create(
            camara=camara,
            fecha_inicio=fecha_inicio,
            observaciones=observaciones,
            usuario_registro=request.user,
            activo=True,
        )
        
        registrar_auditoria(request, 'OTRO', f'Inicio registro de grabacion #{registro.id} para camara {camara}')
        messages.success(request, f"Registro de grabacion iniciado correctamente para {camara}.")
        return redirect('grabacion_detalle', camara_id=camara.id)
    
    contexto = {
        'camara': camara,
    }
    return render(request, 'grabacion_iniciar.html', contexto)


@login_required
def grabacion_iniciar_multiple(request):
    """Inicia un nuevo registro de grabacion para multiples camaras seleccionadas."""
    is_ajax = (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    )

    if request.user.perfil.solo_lectura:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'No tienes permiso para iniciar registros.'}, status=403)
        messages.error(request, "No tienes permiso para iniciar registros.")
        return redirect('home')

    if request.method != 'POST':
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'Metodo no permitido.'}, status=405)
        return redirect('grabacion_lista')

    from Coorporativa.models import RegistroGrabacion
    from datetime import datetime

    next_url = request.POST.get('next', '').strip()
    destino = next_url if (next_url and next_url.startswith('/')) else 'grabacion_lista'

    camaras_ids = request.POST.getlist('camaras_ids')
    fecha_inicio_str = request.POST.get('fecha_inicio', '').strip()
    observaciones = request.POST.get('observaciones', '').strip()

    if not camaras_ids:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'No seleccionaste ninguna camara.'}, status=400)
        messages.warning(request, "No seleccionaste ninguna camara.")
        return redirect(destino)

    if not fecha_inicio_str:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'Debes especificar la fecha de inicio.'}, status=400)
        messages.error(request, "Debes especificar la fecha de inicio.")
        return redirect(destino)

    try:
        fecha_inicio = datetime.strptime(fecha_inicio_str, '%Y-%m-%d').date()
    except ValueError:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'Formato de fecha invalido.'}, status=400)
        messages.error(request, "Formato de fecha invalido.")
        return redirect(destino)

    camaras = Camara.objects.filter(id__in=camaras_ids, activo=True)
    creados = 0
    omitidos = 0
    hoy = timezone.localdate()
    for cam in camaras:
        activo_reg = RegistroGrabacion.objects.filter(camara=cam, activo=True).first()
        if activo_reg:
            if activo_reg.dias_restantes <= 0:
                activo_reg.activo = False
                activo_reg.fecha_cierre = hoy
                activo_reg.save(update_fields=['activo', 'fecha_cierre'])
            else:
                omitidos += 1
                continue
        RegistroGrabacion.objects.create(
            camara=cam,
            fecha_inicio=fecha_inicio,
            observaciones=observaciones,
            usuario_registro=request.user,
            activo=True,
        )
        creados += 1

    if creados > 0:
        registrar_auditoria(request, 'OTRO', f'Inicio registro de grabacion multiple para {creados} camara(s)')

    if is_ajax:
        partes = []
        if creados > 0:
            partes.append(f"Se iniciaron {creados} registro{'s' if creados != 1 else ''} de grabación.")
        if omitidos > 0:
            partes.append(f"{omitidos} cámara{'s' if omitidos != 1 else ''} ya tenían un registro activo y se omitieron.")
        return JsonResponse({
            'ok': True,
            'creados': creados,
            'omitidos': omitidos,
            'level': 'success' if creados > 0 else 'info',
            'message': ' '.join(partes) or 'No hubo cambios para aplicar.',
        })

    if creados > 0:
        messages.success(request, f"Se iniciaron {creados} registro{'s' if creados != 1 else ''} de grabacion.")
    if omitidos > 0:
        messages.info(request, f"{omitidos} camara{'s' if omitidos != 1 else ''} ya tenian un registro activo y se omitieron.")

    return redirect(destino)


@login_required
def grabacion_cerrar(request, registro_id):
    """Cerrar un registro de grabacion activo."""
    if request.user.perfil.solo_lectura:
        messages.error(request, "No tienes permiso para cerrar registros.")
        return redirect('home')
    
    from Coorporativa.models import RegistroGrabacion
    from datetime import date
    
    registro = get_object_or_404(RegistroGrabacion, pk=registro_id, activo=True)
    
    if request.method == 'POST':
        registro.activo = False
        registro.fecha_cierre = date.today()
        registro.save()
        
        registrar_auditoria(request, 'OTRO', f'Cerro registro de grabacion #{registro.id}')
        messages.success(request, "Registro de grabacion cerrado correctamente.")
        return redirect('grabacion_detalle', camara_id=registro.camara.id)
    
    return redirect('grabacion_detalle', camara_id=registro.camara.id)


@login_required
def grabacion_cerrar_multiple(request):
    """Cerrar registros de grabacion activos para multiples camaras seleccionadas."""
    is_ajax = (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in request.headers.get('Accept', '')
    )

    if request.user.perfil.solo_lectura:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'No tienes permiso para cerrar registros.'}, status=403)
        messages.error(request, "No tienes permiso para cerrar registros.")
        return redirect('home')

    if request.method != 'POST':
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'Metodo no permitido.'}, status=405)
        return redirect('grabacion_lista')

    from Coorporativa.models import RegistroGrabacion

    camaras_ids = [cid for cid in request.POST.getlist('camaras_ids') if cid.isdigit()]
    if not camaras_ids:
        if is_ajax:
            return JsonResponse({'ok': False, 'error': 'Selecciona al menos una camara con grabacion activa.'}, status=400)
        messages.warning(request, "Selecciona al menos una camara con grabacion activa.")
        return redirect('grabacion_lista')

    hoy = timezone.localdate()
    activos = RegistroGrabacion.objects.filter(camara_id__in=camaras_ids, activo=True)
    cerrados = activos.update(activo=False, fecha_cierre=hoy)

    if cerrados > 0:
        registrar_auditoria(request, 'OTRO', f'Cerro {cerrados} registro(s) de grabacion de forma multiple')

    if is_ajax:
        msg = (
            f"Se cerraron {cerrados} registro{'s' if cerrados != 1 else ''} de grabación."
            if cerrados > 0
            else "Ninguna de las cámaras seleccionadas tenía una grabación activa."
        )
        return JsonResponse({
            'ok': True,
            'cerrados': cerrados,
            'level': 'success' if cerrados > 0 else 'info',
            'message': msg,
        })

    if cerrados > 0:
        messages.success(request, f"Se cerraron {cerrados} registro{'s' if cerrados != 1 else ''} de grabacion.")
    else:
        messages.info(request, "Ninguna de las camaras seleccionadas tenia una grabacion activa.")

    return redirect('grabacion_lista')