from flask import Blueprint, current_app, redirect, url_for, flash, abort, render_template
from flask_login import login_required

from ..extensions import db
from ..models import Proyecto, CartaIA, Setting
from ..gemini import (GeminiError, generar, SYSTEM_BASE, prompt_analisis,
                      prompt_carta_devolucion, prompt_carta_aprobacion, prompt_resumen)
from ..motor import fecha_limite_devolucion

bp = Blueprint("ia", __name__, url_prefix="/ia")

TITULOS = {
    "analisis": "Analisis IA de observaciones",
    "devolucion": "Carta de devolucion",
    "aprobacion": "Carta de aprobacion",
    "resumen": "Resumen ejecutivo de trazabilidad",
}


@bp.route("/<int:pid>/<tipo>", methods=["POST"])
@login_required
def generar_documento(pid, tipo):
    p = db.session.get(Proyecto, pid) or abort(404)
    if tipo not in TITULOS:
        abort(404)
    try:
        if tipo == "analisis":
            prompt = prompt_analisis(p, p.observaciones_abiertas)
        elif tipo == "devolucion":
            obs = p.observaciones_abiertas
            if not obs:
                flash("No hay observaciones abiertas para la carta de devolucion.", "warning")
                return redirect(url_for("proyectos.detalle", pid=pid))
            plazo = int(Setting.get("plazo_devolucion_dias", "7"))
            prompt = prompt_carta_devolucion(p, obs, plazo,
                                             p.fecha_limite or fecha_limite_devolucion(plazo))
        elif tipo == "aprobacion":
            prompt = prompt_carta_aprobacion(p)
        else:
            prompt = prompt_resumen(p, list(reversed(p.eventos)))
        texto = generar(current_app.config, prompt, system=SYSTEM_BASE)
    except GeminiError as e:
        flash(str(e), "danger")
        return redirect(url_for("proyectos.detalle", pid=pid))

    carta = CartaIA(proyecto_id=p.id, tipo=tipo, contenido=texto)
    db.session.add(carta)
    db.session.commit()
    flash(f"{TITULOS[tipo]} generado con Gemini.", "success")
    return redirect(url_for("ia.ver_carta", cid=carta.id))


@bp.route("/carta/<int:cid>")
@login_required
def ver_carta(cid):
    carta = db.session.get(CartaIA, cid) or abort(404)
    return render_template("ia/carta.html", carta=carta, titulo=TITULOS[carta.tipo])
