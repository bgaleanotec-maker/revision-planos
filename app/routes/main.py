from datetime import datetime, date

from flask import Blueprint, render_template
from flask_login import login_required

from ..extensions import db
from ..models import Proyecto, Observacion, Setting
from ..motor import (ESTADOS, ESTIMACIONES_DEFAULT, estimacion_restante,
                     sumar_dias_habiles)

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


def _dias_en_estado(p):
    """Dias calendario que el proyecto lleva en su estado actual."""
    entrada = p.creado
    for ev in p.eventos:  # ordenados desc; solo transiciones reales de estado
        if ev.estado_destino == p.estado and ev.estado_origen != ev.estado_destino:
            entrada = ev.creado
            break
    return max(0, (datetime.utcnow() - entrada).days)


@bp.route("/pipeline")
@login_required
def pipeline():
    proyectos = Proyecto.query.order_by(Proyecto.creado.asc()).all()
    estimaciones = {k: int(Setting.get(f"est_{k}", v))
                    for k, v in ESTIMACIONES_DEFAULT.items()}

    columnas = []
    for key, est in ESTADOS.items():
        tarjetas = []
        for p in (x for x in proyectos if x.estado == key):
            dias = _dias_en_estado(p)
            est_estado = estimaciones[key]
            restante = estimacion_restante(key, estimaciones)
            tarjetas.append({
                "p": p,
                "dias": dias,
                "atrasado": est_estado and dias > est_estado,
                "restante": restante,
                "eta": sumar_dias_habiles(date.today(), restante) if key != "CERRADO" else None,
                "progreso": round(est["orden"] / len(ESTADOS) * 100),
            })
        columnas.append({"key": key, "est": est, "estimado": estimaciones[key],
                         "tarjetas": tarjetas})

    cerrados = [p for p in proyectos if p.estado == "CERRADO" and p.entregado_en]
    ciclos = [(p.entregado_en - p.creado).days for p in cerrados]
    metricas = {
        "activos": sum(1 for p in proyectos if p.estado != "CERRADO"),
        "ciclo_prom": round(sum(ciclos) / len(ciclos)) if ciclos else "—",
        "atrasados": sum(1 for c in columnas for t in c["tarjetas"] if t["atrasado"]),
        "est_total": sum(v for k, v in estimaciones.items()
                         if k not in ("EN_CORRECCION", "CORRECCION_AUDITORIA", "CERRADO")),
    }
    return render_template("pipeline.html", columnas=columnas, metricas=metricas)


@bp.route("/bpmn")
@login_required
def bpmn():
    proyectos = Proyecto.query.order_by(Proyecto.creado.desc()).all()
    conteo_estados = {k: sum(1 for p in proyectos if p.estado == k) for k in ESTADOS}
    return render_template("bpmn.html", estados=ESTADOS, proyectos=proyectos,
                           conteo=conteo_estados)
