"""Cliente Gemini con API key configurable.

La key se lee primero de la BD (Setting 'gemini_api_key', editable en /admin)
y si no existe, de la variable de entorno GEMINI_API_KEY. Funciona con keys
clasicas de AI Studio (AIza...) y con keys de Vertex Express (AQ. ...): ambas
autentican contra generativelanguage.googleapis.com via header x-goog-api-key.
"""

import requests

from .models import Setting

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(Exception):
    pass


def _config(app_config):
    api_key = Setting.get("gemini_api_key", app_config.get("GEMINI_API_KEY", ""))
    model = Setting.get("gemini_model", app_config.get("GEMINI_MODEL", "gemini-2.0-flash"))
    return api_key, model


def generar(app_config, prompt, system=None, temperature=0.4):
    api_key, model = _config(app_config)
    if not api_key:
        raise GeminiError(
            "No hay API key de Gemini configurada. Un administrador puede "
            "registrarla en Configuracion."
        )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "maxOutputTokens": 2048},
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    try:
        r = requests.post(
            ENDPOINT.format(model=model),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=body,
            timeout=60,
        )
    except requests.RequestException as e:
        raise GeminiError(f"No fue posible conectar con Gemini: {e}")

    if r.status_code == 429:
        raise GeminiError(
            "La cuota o los creditos de la API key estan agotados (429). "
            "Recarga creditos en https://ai.studio/projects o configura otra key."
        )
    if r.status_code in (401, 403):
        raise GeminiError("La API key fue rechazada por Google (permisos o key invalida).")
    if r.status_code != 200:
        raise GeminiError(f"Error {r.status_code} de Gemini: {r.text[:300]}")

    data = r.json()
    try:
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError):
        raise GeminiError(f"Respuesta inesperada de Gemini: {str(data)[:300]}")


def probar_key(api_key, model="gemini-2.0-flash"):
    """Prueba rapida de una key antes de guardarla. Devuelve (ok, mensaje)."""
    try:
        r = requests.post(
            ENDPOINT.format(model=model),
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": "Responde: OK"}]}],
                  "generationConfig": {"maxOutputTokens": 10}},
            timeout=30,
        )
    except requests.RequestException as e:
        return False, f"Sin conexion: {e}"
    if r.status_code == 200:
        return True, "Key valida y con creditos disponibles."
    if r.status_code == 429:
        return False, ("La key autentica pero no tiene creditos/cuota disponible (429). "
                       "Se guardo de todas formas; recarga en https://ai.studio/projects.")
    return False, f"Google respondio {r.status_code}: {r.text[:200]}"


# ------------------------------------------------------------- prompts IA

SYSTEM_BASE = (
    "Eres el asistente tecnico del proceso de revision, aprobacion, auditoria y "
    "entrega de planos de construccion. Escribes en espanol formal colombiano, "
    "con precision tecnica y sin inventar datos que no esten en el contexto."
)


def prompt_analisis(proyecto, observaciones):
    obs = "\n".join(f"- [{o.severidad}] {o.texto}" for o in observaciones) or "- (sin observaciones)"
    return (
        f"Proyecto: {proyecto.nombre} (codigo {proyecto.codigo}), estado {proyecto.estado}, "
        f"revision actual {proyecto.revision_actual.etiqueta if proyecto.revision_actual else 'N/A'}.\n"
        f"Observaciones abiertas:\n{obs}\n\n"
        "Analiza las observaciones: clasifica su criticidad real, agrupalas por tema "
        "(tecnico, normativo, documental, formato), indica cuales bloquean la aprobacion "
        "y sugiere el orden de correccion. Maximo 250 palabras, en vinetas."
    )


def prompt_carta_devolucion(proyecto, observaciones, plazo_dias, fecha_limite):
    obs = "\n".join(f"- {o.texto} (severidad {o.severidad})" for o in observaciones)
    return (
        f"Redacta la carta formal de devolucion de documentos del proyecto "
        f"{proyecto.nombre} (codigo {proyecto.codigo}) dirigida al disenador/constructor "
        f"{proyecto.disenador or 'responsable del diseno'}.\n"
        f"Observaciones a corregir:\n{obs}\n"
        f"Plazo de correccion: {plazo_dias} dias habiles (fecha limite {fecha_limite}).\n"
        "Incluye: asunto, saludo, contexto de la revision, lista numerada de observaciones, "
        "plazo, solicitud de agendar la siguiente cita de revision y despedida formal. "
        "Firma como 'Equipo de Interventoria - Revision de Planos'."
    )


def prompt_carta_aprobacion(proyecto):
    rev = proyecto.revision_actual.etiqueta if proyecto.revision_actual else "final"
    return (
        f"Redacta la carta formal de aprobacion del proyecto {proyecto.nombre} "
        f"(codigo {proyecto.codigo}, codigo oficial {proyecto.codigo_oficial or proyecto.codigo}), "
        f"revision {rev}, cliente {proyecto.cliente or 'el cliente'}.\n"
        "La carta certifica que los documentos surtieron el ciclo completo de revision "
        "tecnica, validacion presencial, aprobacion en el sistema C4C y aplicacion del "
        "sello oficial, y que la version final queda lista para auditoria y entrega. "
        "Incluye asunto, cuerpo formal y firma 'Equipo de Interventoria - Revision de Planos'."
    )


def prompt_resumen(proyecto, eventos):
    linea = "\n".join(
        f"- {e.creado:%Y-%m-%d %H:%M} | {e.usuario} | {e.accion} "
        f"({e.estado_origen} -> {e.estado_destino}) {e.detalle[:120]}"
        for e in eventos
    )
    n_rev = len(proyecto.revisiones)
    return (
        f"Proyecto {proyecto.nombre} (codigo {proyecto.codigo}), estado actual "
        f"{proyecto.estado}, {n_rev} revisiones generadas.\n"
        f"Bitacora de trazabilidad:\n{linea}\n\n"
        "Genera un resumen ejecutivo de la trazabilidad para un comite directivo: "
        "estado actual, hitos cumplidos, numero de ciclos de correccion, riesgos o "
        "demoras visibles y proximo paso del flujo. Maximo 200 palabras."
    )
