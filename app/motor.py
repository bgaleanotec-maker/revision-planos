"""Motor del flujo BPMN 2.0 de revision, aprobacion, auditoria y entrega de planos.

Maquina de estados pura (sin dependencias de Flask ni de la BD) que codifica el
flujo del documento "Paso a paso detallado del flujo de revision de planos":

  RECEPCION -> EN_REVISION -(obs)-> EN_CORRECCION -> EN_REVISION (bucle 5-6)
  EN_REVISION -(sin obs)-> VALIDACION_TECNICA -> APROBACION_C4C
  -> APROBADO_SELLADO -> EN_AUDITORIA -(hallazgos)-> CORRECCION_AUDITORIA
  -> EN_AUDITORIA -(aprueba)-> ENTREGA_CLIENTE -> CERRADO
"""

from datetime import date, timedelta

# ---------------------------------------------------------------- estados

ESTADOS = {
    "RECEPCION": {
        "orden": 1,
        "nombre": "Recepcion del proyecto",
        "fase": "I",
        "descripcion": "Identificacion del paquete documental y organizacion inicial de carpetas (pasos 1-2).",
        "color": "#06b6d4",
        "icono": "fa-inbox",
        "lane": "revisor",
    },
    "EN_REVISION": {
        "orden": 2,
        "nombre": "Revision con observaciones",
        "fase": "II",
        "descripcion": "Revision tecnica de los documentos. Gateway: con observaciones se devuelve; sin observaciones avanza (pasos 3-5, 9-10).",
        "color": "#3b82f6",
        "icono": "fa-magnifying-glass",
        "lane": "revisor",
    },
    "EN_CORRECCION": {
        "orden": 3,
        "nombre": "Devuelto a correccion",
        "fase": "II",
        "descripcion": "Constructor/disenador corrige y genera nueva revision dentro del plazo parametrizable (pasos 6-8).",
        "color": "#f97316",
        "icono": "fa-rotate-left",
        "lane": "constructor",
    },
    "VALIDACION_TECNICA": {
        "orden": 4,
        "nombre": "Validacion tecnica final",
        "fase": "III",
        "descripcion": "Validacion interna tecnica final presencial (paso 11).",
        "color": "#8b5cf6",
        "icono": "fa-clipboard-check",
        "lane": "revisor",
    },
    "APROBACION_C4C": {
        "orden": 5,
        "nombre": "Aprobacion en sistema C4C",
        "fase": "III",
        "descripcion": "Cargue en C4C. Documentacion incompleta queda 'en tramite'; completa pasa a aprobado (paso 12).",
        "color": "#8b5cf6",
        "icono": "fa-cloud-arrow-up",
        "lane": "revisor",
    },
    "APROBADO_SELLADO": {
        "orden": 6,
        "nombre": "Aprobacion y sello",
        "fase": "IV",
        "descripcion": "Limpieza, sello oficial, carta de aprobacion, codigo oficial y conservacion de versiones (pasos 13-17).",
        "color": "#10b981",
        "icono": "fa-stamp",
        "lane": "revisor",
    },
    "EN_AUDITORIA": {
        "orden": 7,
        "nombre": "En auditoria",
        "fase": "V",
        "descripcion": "Paquete preparado y enviado; auditoria valida sello, codigos, versiones y trazabilidad (pasos 18-20).",
        "color": "#f59e0b",
        "icono": "fa-shield-halved",
        "lane": "auditor",
    },
    "CORRECCION_AUDITORIA": {
        "orden": 8,
        "nombre": "Correccion de hallazgos",
        "fase": "V",
        "descripcion": "Se corrigen los hallazgos de auditoria y se reenvia el paquete (paso 21).",
        "color": "#ef4444",
        "icono": "fa-triangle-exclamation",
        "lane": "revisor",
    },
    "ENTREGA_CLIENTE": {
        "orden": 9,
        "nombre": "Entrega al cliente",
        "fase": "VI",
        "descripcion": "Paquete final confirmado y entregado formalmente al cliente (pasos 22-23).",
        "color": "#10b981",
        "icono": "fa-paper-plane",
        "lane": "cliente",
    },
    "CERRADO": {
        "orden": 10,
        "nombre": "Cierre documental",
        "fase": "VI",
        "descripcion": "Archivo historico, evidencias y cierre interno con trazabilidad completa (paso 24).",
        "color": "#94a3b8",
        "icono": "fa-box-archive",
        "lane": "revisor",
    },
}

# ------------------------------------------------------------ transiciones
# (estado_origen, accion) -> {destino, roles, gateway, etiqueta}

TRANSICIONES = {
    ("RECEPCION", "iniciar_revision"): {
        "destino": "EN_REVISION",
        "roles": {"admin", "revisor"},
        "etiqueta": "Iniciar revision tecnica",
    },
    ("EN_REVISION", "devolver"): {
        "destino": "EN_CORRECCION",
        "roles": {"admin", "revisor"},
        "gateway": "Tiene observaciones? SI",
        "etiqueta": "Registrar observaciones y devolver",
        "requiere_observaciones": True,
    },
    ("EN_REVISION", "aprobar_revision"): {
        "destino": "VALIDACION_TECNICA",
        "roles": {"admin", "revisor"},
        "gateway": "Tiene observaciones? NO",
        "etiqueta": "Sin observaciones: pasar a validacion",
    },
    ("EN_CORRECCION", "entregar_correccion"): {
        "destino": "EN_REVISION",
        "roles": {"admin", "constructor"},
        "etiqueta": "Entregar correccion (nueva revision)",
        "crea_revision": True,
    },
    ("VALIDACION_TECNICA", "rechazar_validacion"): {
        "destino": "EN_CORRECCION",
        "roles": {"admin", "revisor"},
        "gateway": "Cumple tecnica y normativamente? NO",
        "etiqueta": "No cumple: devolver a correccion",
        "requiere_observaciones": True,
    },
    ("VALIDACION_TECNICA", "aprobar_validacion"): {
        "destino": "APROBACION_C4C",
        "roles": {"admin", "revisor"},
        "gateway": "Cumple tecnica y normativamente? SI",
        "etiqueta": "Cumple: aprobar para C4C",
    },
    ("APROBACION_C4C", "aprobar_c4c"): {
        "destino": "APROBADO_SELLADO",
        "roles": {"admin", "revisor"},
        "etiqueta": "Documentacion completa: aprobar y sellar",
        "requiere_docs_completos": True,
    },
    ("APROBADO_SELLADO", "enviar_auditoria"): {
        "destino": "EN_AUDITORIA",
        "roles": {"admin", "revisor"},
        "etiqueta": "Preparar paquete y enviar a auditoria",
    },
    ("EN_AUDITORIA", "rechazar_auditoria"): {
        "destino": "CORRECCION_AUDITORIA",
        "roles": {"admin", "auditor"},
        "gateway": "Auditoria aprueba? NO",
        "etiqueta": "Registrar hallazgos de auditoria",
        "requiere_observaciones": True,
    },
    ("EN_AUDITORIA", "aprobar_auditoria"): {
        "destino": "ENTREGA_CLIENTE",
        "roles": {"admin", "auditor"},
        "gateway": "Auditoria aprueba? SI",
        "etiqueta": "Auditoria aprueba el paquete",
    },
    ("CORRECCION_AUDITORIA", "reenviar_auditoria"): {
        "destino": "EN_AUDITORIA",
        "roles": {"admin", "revisor"},
        "etiqueta": "Hallazgos corregidos: reenviar a auditoria",
    },
    ("ENTREGA_CLIENTE", "cerrar"): {
        "destino": "CERRADO",
        "roles": {"admin", "revisor"},
        "etiqueta": "Confirmar entrega y cerrar expediente",
    },
}

# Checklist documental de la recepcion (segundo ajuste del documento).
CATEGORIAS_DOCUMENTOS = {
    "Planimetria": [
        "Plantas",
        "Isometricos",
        "Detalles",
        "Alzados",
        "Cortes",
    ],
    "Documentacion": [
        "Especificaciones Tecnicas",
        "Memorias",
        "Manuales",
        "Disponibilidad",
        "Licencia de Construccion (cuando aplique)",
        "Carta Estructural (cuando aplique)",
    ],
}


# Duracion estimada por estado en dias habiles (parametrizable en Configuracion).
ESTIMACIONES_DEFAULT = {
    "RECEPCION": 1,
    "EN_REVISION": 3,
    "EN_CORRECCION": 7,
    "VALIDACION_TECNICA": 2,
    "APROBACION_C4C": 1,
    "APROBADO_SELLADO": 1,
    "EN_AUDITORIA": 3,
    "CORRECCION_AUDITORIA": 2,
    "ENTREGA_CLIENTE": 1,
    "CERRADO": 0,
}


def estimacion_restante(estado_actual, estimaciones):
    """Dias habiles estimados desde el estado actual hasta el cierre (camino feliz)."""
    orden_actual = ESTADOS[estado_actual]["orden"]
    return sum(
        int(estimaciones.get(k, ESTIMACIONES_DEFAULT[k]))
        for k, e in ESTADOS.items()
        if e["orden"] >= orden_actual and k != "CERRADO"
        and k not in ("EN_CORRECCION", "CORRECCION_AUDITORIA")  # bucles: solo si estas dentro
    ) + (
        int(estimaciones.get(estado_actual, ESTIMACIONES_DEFAULT[estado_actual]))
        if estado_actual in ("EN_CORRECCION", "CORRECCION_AUDITORIA") else 0
    )


def acciones_disponibles(estado, rol):
    """Acciones que un rol puede ejecutar desde un estado."""
    out = []
    for (origen, accion), t in TRANSICIONES.items():
        if origen == estado and rol in t["roles"]:
            out.append({"accion": accion, **t})
    return out


def puede_transicionar(estado, accion, rol):
    t = TRANSICIONES.get((estado, accion))
    if t is None:
        return None, "Transicion no valida desde el estado actual."
    if rol not in t["roles"]:
        return None, "Tu rol no tiene permiso para esta accion."
    return t, None


def sumar_dias_habiles(desde, dias):
    """Fecha limite sumando dias habiles (lunes-viernes)."""
    actual = desde
    restantes = int(dias)
    while restantes > 0:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            restantes -= 1
    return actual


def fecha_limite_devolucion(plazo_dias, desde=None):
    return sumar_dias_habiles(desde or date.today(), plazo_dias)
