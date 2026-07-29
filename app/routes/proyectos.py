import os
import uuid
from datetime import datetime

from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort, current_app, send_from_directory)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from ..extensions import db
from ..models import Proyecto, Documento, Revision, Observacion, Evento, Setting, Archivo
from ..motor import (ESTADOS, CATEGORIAS_DOCUMENTOS, acciones_disponibles,
                     puede_transicionar, fecha_limite_devolucion)

bp = Blueprint("proyectos", __name__, url_prefix="/proyectos")

EXTENSIONES_PERMITIDAS = {"pdf", "dwg", "dxf", "png", "jpg", "jpeg", "zip",
                          "docx", "xlsx", "kmz", "rvt", "ifc"}


def _carpeta_uploads():
    carpeta = os.path.join(os.path.dirname(current_app.root_path), "instance", "uploads")
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def _registrar(proyecto, accion, origen="", destino="", detalle=""):
    db.session.add(Evento(
        proyecto_id=proyecto.id, usuario=current_user.nombre, accion=accion,
        estado_origen=origen, estado_destino=destino, detalle=detalle,
    ))


@bp.route("/")
@login_required
def lista():
    proyectos = Proyecto.query.order_by(Proyecto.creado.desc()).all()
    return render_template("proyectos/lista.html", proyectos=proyectos, estados=ESTADOS)


@bp.route("/nuevo", methods=["GET", "POST"])
@login_required
def nuevo():
    if current_user.rol not in ("admin", "revisor"):
        flash("Solo el revisor o el administrador pueden crear proyectos.", "warning")
        return redirect(url_for("proyectos.lista"))
    if request.method == "POST":
        codigo = request.form["codigo"].strip()
        if Proyecto.query.filter_by(codigo=codigo).first():
            flash("Ya existe un proyecto con ese codigo.", "danger")
        else:
            p = Proyecto(
                nombre=request.form["nombre"].strip(),
                codigo=codigo,
                cliente=request.form.get("cliente", "").strip(),
                responsable=request.form.get("responsable", "").strip(),
                disenador=request.form.get("disenador", "").strip(),
            )
            db.session.add(p)
            db.session.flush()
            # Checklist documental de recepcion segun el documento del proceso.
            marcados = request.form.getlist("docs")
            for cat, items in CATEGORIAS_DOCUMENTOS.items():
                for item in items:
                    requerido = "cuando aplique" not in item
                    db.session.add(Documento(
                        proyecto_id=p.id, categoria=cat, nombre=item,
                        requerido=requerido,
                        recibido=f"{cat}|{item}" in marcados,
                    ))
            db.session.add(Revision(proyecto_id=p.id, numero=1,
                                    autor=p.disenador or "Disenador",
                                    comentario="Version inicial recibida"))
            _registrar(p, "crear_proyecto", "", "RECEPCION",
                       f"Proyecto {p.nombre} recibido")
            db.session.commit()
            flash("Proyecto creado. Checklist documental inicializado.", "success")
            return redirect(url_for("proyectos.detalle", pid=p.id))
    return render_template("proyectos/nuevo.html", categorias=CATEGORIAS_DOCUMENTOS)


@bp.route("/<int:pid>")
@login_required
def detalle(pid):
    p = db.session.get(Proyecto, pid) or abort(404)
    acciones = acciones_disponibles(p.estado, current_user.rol)
    plazo = int(Setting.get("plazo_devolucion_dias", "7"))
    return render_template("proyectos/detalle.html", p=p, estados=ESTADOS,
                           acciones=acciones, plazo=plazo)


@bp.route("/<int:pid>/documento/<int:did>/toggle", methods=["POST"])
@login_required
def toggle_documento(pid, did):
    d = db.session.get(Documento, did) or abort(404)
    if d.proyecto_id != pid:
        abort(404)
    d.recibido = not d.recibido
    db.session.commit()
    return redirect(url_for("proyectos.detalle", pid=pid))


@bp.route("/<int:pid>/observacion", methods=["POST"])
@login_required
def agregar_observacion(pid):
    p = db.session.get(Proyecto, pid) or abort(404)
    if current_user.rol not in ("admin", "revisor", "auditor"):
        flash("Tu rol no registra observaciones.", "warning")
        return redirect(url_for("proyectos.detalle", pid=pid))
    texto = request.form.get("texto", "").strip()
    if texto and p.revision_actual:
        origen = "auditoria" if current_user.rol == "auditor" else "revision"
        db.session.add(Observacion(
            revision_id=p.revision_actual.id, texto=texto,
            severidad=request.form.get("severidad", "media"), origen=origen,
        ))
        _registrar(p, "registrar_observacion", p.estado, p.estado, texto[:200])
        db.session.commit()
        flash("Observacion registrada.", "success")
    return redirect(url_for("proyectos.detalle", pid=pid))


@bp.route("/<int:pid>/observacion/<int:oid>/cerrar", methods=["POST"])
@login_required
def cerrar_observacion(pid, oid):
    p = db.session.get(Proyecto, pid) or abort(404)
    o = db.session.get(Observacion, oid) or abort(404)
    o.estado = "cerrada"
    o.cerrado_en = datetime.utcnow()
    _registrar(p, "cerrar_observacion", p.estado, p.estado, o.texto[:200])
    db.session.commit()
    flash("Observacion cerrada.", "success")
    return redirect(url_for("proyectos.detalle", pid=pid))


@bp.route("/<int:pid>/archivo", methods=["POST"])
@login_required
def subir_archivo(pid):
    p = db.session.get(Proyecto, pid) or abort(404)
    f = request.files.get("archivo")
    if not f or not f.filename:
        flash("Selecciona un archivo.", "warning")
        return redirect(url_for("proyectos.detalle", pid=pid))
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in EXTENSIONES_PERMITIDAS:
        flash(f"Extension .{ext} no permitida. Usa: {', '.join(sorted(EXTENSIONES_PERMITIDAS))}.", "danger")
        return redirect(url_for("proyectos.detalle", pid=pid))
    nombre_seguro = secure_filename(f.filename) or f"archivo.{ext}"
    guardado = f"{uuid.uuid4().hex[:10]}_{nombre_seguro}"
    ruta = os.path.join(_carpeta_uploads(), guardado)
    f.save(ruta)
    a = Archivo(
        proyecto_id=p.id,
        revision_id=p.revision_actual.id if p.revision_actual else None,
        nombre_original=f.filename, nombre_guardado=guardado,
        tamano=os.path.getsize(ruta), subido_por=current_user.nombre,
    )
    db.session.add(a)
    _registrar(p, "subir_archivo", p.estado, p.estado,
               f"Archivo '{f.filename}' cargado sobre "
               f"{p.revision_actual.etiqueta if p.revision_actual else 'el expediente'}")
    db.session.commit()
    flash(f"Archivo '{f.filename}' cargado al expediente.", "success")
    return redirect(url_for("proyectos.detalle", pid=pid))


@bp.route("/<int:pid>/archivo/<int:aid>/descargar")
@login_required
def descargar_archivo(pid, aid):
    a = db.session.get(Archivo, aid) or abort(404)
    if a.proyecto_id != pid:
        abort(404)
    return send_from_directory(_carpeta_uploads(), a.nombre_guardado,
                               as_attachment=True, download_name=a.nombre_original)


@bp.route("/<int:pid>/accion/<accion>", methods=["POST"])
@login_required
def transicion(pid, accion):
    p = db.session.get(Proyecto, pid) or abort(404)
    t, error = puede_transicionar(p.estado, accion, current_user.rol)
    if error:
        flash(error, "danger")
        return redirect(url_for("proyectos.detalle", pid=pid))

    # Guardas del gateway segun el documento del proceso.
    if t.get("requiere_observaciones") and not p.observaciones_abiertas:
        flash("Este camino exige observaciones abiertas registradas.", "warning")
        return redirect(url_for("proyectos.detalle", pid=pid))
    if accion == "aprobar_revision" and p.observaciones_abiertas:
        flash("No puedes avanzar sin observaciones: hay observaciones abiertas. "
              "Cierralas o devuelve el proyecto a correccion.", "warning")
        return redirect(url_for("proyectos.detalle", pid=pid))
    if t.get("requiere_docs_completos") and not p.documentos_completos:
        flash("C4C queda 'en tramite': el checklist documental requerido esta "
              "incompleto. Marca los documentos recibidos en la recepcion.", "warning")
        return redirect(url_for("proyectos.detalle", pid=pid))

    origen = p.estado
    p.estado = t["destino"]
    detalle = request.form.get("detalle", "").strip()

    if accion == "devolver" or accion == "rechazar_validacion":
        plazo = int(Setting.get("plazo_devolucion_dias", "7"))
        p.fecha_limite = fecha_limite_devolucion(plazo)
        detalle = detalle or (f"Devuelto con {len(p.observaciones_abiertas)} observaciones. "
                              f"Plazo {plazo} dias habiles (limite {p.fecha_limite}).")
    if t.get("crea_revision"):
        n = (p.revision_actual.numero if p.revision_actual else 0) + 1
        db.session.add(Revision(proyecto_id=p.id, numero=n, autor=current_user.nombre,
                                comentario=detalle or f"Correccion entregada (R{n})"))
        # Al entregar correccion las observaciones abiertas pasan a cerradas.
        for o in p.observaciones_abiertas:
            o.estado = "cerrada"
            o.cerrado_en = datetime.utcnow()
        p.fecha_limite = None
    if accion == "aprobar_c4c":
        p.codigo_oficial = request.form.get("codigo_oficial", "").strip() or f"{p.codigo}-APR"
        p.sellado_en = datetime.utcnow()
        detalle = detalle or f"Aprobado en C4C. Codigo oficial {p.codigo_oficial}, sello aplicado."
    if accion == "cerrar":
        p.entregado_en = p.entregado_en or datetime.utcnow()
    if accion == "aprobar_auditoria":
        p.entregado_en = datetime.utcnow()

    _registrar(p, accion, origen, p.estado, detalle or t["etiqueta"])
    db.session.commit()
    flash(f"{t['etiqueta']}: {ESTADOS[p.estado]['nombre']}.", "success")
    return redirect(url_for("proyectos.detalle", pid=pid))
