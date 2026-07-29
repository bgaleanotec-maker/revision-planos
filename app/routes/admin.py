from functools import wraps

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user

from ..extensions import db
from ..models import Setting, User, ROLES
from ..gemini import probar_key
from ..motor import ESTADOS, ESTIMACIONES_DEFAULT

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.rol != "admin":
            flash("Solo el administrador accede a la configuracion.", "warning")
            return redirect(url_for("main.dashboard"))
        return f(*args, **kwargs)
    return wrapper


def _mask(key):
    return f"{key[:6]}...{key[-4:]}" if len(key) > 12 else ("(configurada)" if key else "")


@bp.route("/configuracion", methods=["GET", "POST"])
@admin_required
def configuracion():
    if request.method == "POST":
        seccion = request.form.get("seccion")
        if seccion == "gemini":
            key = request.form.get("gemini_api_key", "").strip()
            model = request.form.get("gemini_model", "gemini-2.0-flash").strip()
            Setting.set("gemini_model", model)
            if key:
                ok, msg = probar_key(key, model)
                Setting.set("gemini_api_key", key)
                flash(f"API key guardada. {msg}", "success" if ok else "warning")
            else:
                flash("Modelo actualizado.", "success")
        elif seccion == "parametros":
            plazo = request.form.get("plazo_devolucion_dias", "7").strip()
            if plazo.isdigit() and 1 <= int(plazo) <= 60:
                Setting.set("plazo_devolucion_dias", plazo)
                flash(f"Plazo de devolucion: {plazo} dias habiles.", "success")
            else:
                flash("El plazo debe ser un entero entre 1 y 60.", "danger")
        elif seccion == "estimaciones":
            for k in ESTIMACIONES_DEFAULT:
                v = request.form.get(f"est_{k}", "").strip()
                if v.isdigit() and 0 <= int(v) <= 90:
                    Setting.set(f"est_{k}", v)
            flash("Estimaciones por etapa actualizadas.", "success")
        db.session.commit()
        return redirect(url_for("admin.configuracion"))

    key = Setting.get("gemini_api_key", "")
    return render_template(
        "admin/configuracion.html",
        gemini_key_mask=_mask(key),
        gemini_model=Setting.get("gemini_model", "gemini-2.0-flash"),
        plazo=Setting.get("plazo_devolucion_dias", "7"),
        estimaciones={k: Setting.get(f"est_{k}", str(v))
                      for k, v in ESTIMACIONES_DEFAULT.items()},
        estados=ESTADOS,
        usuarios=User.query.order_by(User.id).all(),
        roles=ROLES,
    )
