from flask import Blueprint, render_template
from flask_login import login_required

from ..extensions import db
from ..models import Proyecto, Observacion
from ..motor import ESTADOS

bp = Blueprint("main", __name__)


@bp.route("/health")
def health():
    return {"status": "ok"}


@bp.route("/")
@login_required
def dashboard():
    proyectos = Proyecto.query.order_by(Proyecto.creado.desc()).all()
    total = len(proyectos)
    en_bucle = sum(1 for p in proyectos if p.estado in ("EN_REVISION", "EN_CORRECCION"))
    en_auditoria = sum(1 for p in proyectos if p.estado in ("EN_AUDITORIA", "CORRECCION_AUDITORIA"))
    entregados = sum(1 for p in proyectos if p.estado in ("ENTREGA_CLIENTE", "CERRADO"))
    obs_abiertas = Observacion.query.filter_by(estado="abierta").count()
    revs = [len(p.revisiones) for p in proyectos if p.revisiones]
    prom_rev = round(sum(revs) / len(revs), 1) if revs else 0
    vencidos = sum(1 for p in proyectos if p.vencido)
    return render_template(
        "dashboard.html",
        proyectos=proyectos, estados=ESTADOS,
        kpis={
            "total": total, "en_bucle": en_bucle, "en_auditoria": en_auditoria,
            "entregados": entregados, "obs_abiertas": obs_abiertas,
            "prom_rev": prom_rev, "vencidos": vencidos,
        },
    )


@bp.route("/bpmn")
@login_required
def bpmn():
    proyectos = Proyecto.query.order_by(Proyecto.creado.desc()).all()
    conteo_estados = {k: sum(1 for p in proyectos if p.estado == k) for k in ESTADOS}
    return render_template("bpmn.html", estados=ESTADOS, proyectos=proyectos,
                           conteo=conteo_estados)
