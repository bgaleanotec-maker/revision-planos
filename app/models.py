from datetime import datetime, date

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from .extensions import db, login_manager

ROLES = {
    "admin": "Administrador",
    "revisor": "Revisor tecnico / Interventoria",
    "constructor": "Constructor / Disenador",
    "auditor": "Auditoria",
}


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    nombre = db.Column(db.String(120), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default="revisor")
    password_hash = db.Column(db.String(255), nullable=False)

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def rol_nombre(self):
        return ROLES.get(self.rol, self.rol)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Setting(db.Model):
    """Parametros configurables (API key de Gemini, plazo de devolucion, etc.)."""
    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text, default="")

    @staticmethod
    def get(key, default=""):
        s = db.session.get(Setting, key)
        return s.value if s and s.value else default

    @staticmethod
    def set(key, value):
        s = db.session.get(Setting, key)
        if s is None:
            s = Setting(key=key)
            db.session.add(s)
        s.value = value


class Proyecto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(200), nullable=False)
    codigo = db.Column(db.String(60), unique=True, nullable=False)
    codigo_oficial = db.Column(db.String(60), default="")  # asignado al sellar
    cliente = db.Column(db.String(200), default="")
    responsable = db.Column(db.String(200), default="")
    disenador = db.Column(db.String(200), default="")
    estado = db.Column(db.String(30), nullable=False, default="RECEPCION")
    fecha_limite = db.Column(db.Date)  # plazo de devolucion vigente
    creado = db.Column(db.DateTime, default=datetime.utcnow)
    sellado_en = db.Column(db.DateTime)
    entregado_en = db.Column(db.DateTime)

    documentos = db.relationship("Documento", backref="proyecto", lazy=True,
                                 cascade="all, delete-orphan")
    revisiones = db.relationship("Revision", backref="proyecto", lazy=True,
                                 order_by="Revision.numero",
                                 cascade="all, delete-orphan")
    eventos = db.relationship("Evento", backref="proyecto", lazy=True,
                              order_by="Evento.creado.desc()",
                              cascade="all, delete-orphan")

    @property
    def revision_actual(self):
        return self.revisiones[-1] if self.revisiones else None

    @property
    def observaciones_abiertas(self):
        return [o for r in self.revisiones for o in r.observaciones if o.estado == "abierta"]

    @property
    def documentos_completos(self):
        pendientes = [d for d in self.documentos if d.requerido and not d.recibido]
        return len(pendientes) == 0

    @property
    def vencido(self):
        return (self.estado == "EN_CORRECCION" and self.fecha_limite
                and date.today() > self.fecha_limite)


class Documento(db.Model):
    """Checklist documental de la recepcion (planimetria y documentacion)."""
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("proyecto.id"), nullable=False)
    categoria = db.Column(db.String(60), nullable=False)   # Planimetria / Documentacion
    nombre = db.Column(db.String(120), nullable=False)
    requerido = db.Column(db.Boolean, default=True)
    recibido = db.Column(db.Boolean, default=False)


class Revision(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("proyecto.id"), nullable=False)
    numero = db.Column(db.Integer, nullable=False)  # R1, R2, ...
    fecha = db.Column(db.DateTime, default=datetime.utcnow)
    autor = db.Column(db.String(120), default="")
    comentario = db.Column(db.Text, default="")

    observaciones = db.relationship("Observacion", backref="revision", lazy=True,
                                    cascade="all, delete-orphan")

    @property
    def etiqueta(self):
        return f"R{self.numero}"


class Observacion(db.Model):
    """Hallazgos de revision o de auditoria, con ciclo de vida abierta/cerrada."""
    id = db.Column(db.Integer, primary_key=True)
    revision_id = db.Column(db.Integer, db.ForeignKey("revision.id"), nullable=False)
    texto = db.Column(db.Text, nullable=False)
    origen = db.Column(db.String(20), default="revision")  # revision | auditoria
    severidad = db.Column(db.String(20), default="media")  # baja | media | alta
    estado = db.Column(db.String(20), default="abierta")   # abierta | cerrada
    creado = db.Column(db.DateTime, default=datetime.utcnow)
    cerrado_en = db.Column(db.DateTime)


class Archivo(db.Model):
    """Planos y soportes cargados al expediente (PDF, DWG, imagenes, etc.)."""
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("proyecto.id"), nullable=False)
    revision_id = db.Column(db.Integer, db.ForeignKey("revision.id"))
    nombre_original = db.Column(db.String(255), nullable=False)
    nombre_guardado = db.Column(db.String(255), nullable=False)
    tamano = db.Column(db.Integer, default=0)
    subido_por = db.Column(db.String(120), default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)

    proyecto = db.relationship("Proyecto", backref=db.backref(
        "archivos", lazy=True, order_by="Archivo.creado.desc()",
        cascade="all, delete-orphan"))
    revision = db.relationship("Revision", backref=db.backref("archivos", lazy=True))

    @property
    def tamano_legible(self):
        kb = (self.tamano or 0) / 1024
        return f"{kb/1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB"


class Evento(db.Model):
    """Bitacora de trazabilidad: cada transicion y accion relevante queda registrada."""
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("proyecto.id"), nullable=False)
    usuario = db.Column(db.String(120), default="sistema")
    accion = db.Column(db.String(60), nullable=False)
    estado_origen = db.Column(db.String(30), default="")
    estado_destino = db.Column(db.String(30), default="")
    detalle = db.Column(db.Text, default="")
    creado = db.Column(db.DateTime, default=datetime.utcnow)


class CartaIA(db.Model):
    """Documentos generados con Gemini (cartas, analisis, resumenes)."""
    id = db.Column(db.Integer, primary_key=True)
    proyecto_id = db.Column(db.Integer, db.ForeignKey("proyecto.id"), nullable=False)
    tipo = db.Column(db.String(30), nullable=False)  # devolucion | aprobacion | analisis | resumen
    contenido = db.Column(db.Text, nullable=False)
    creado = db.Column(db.DateTime, default=datetime.utcnow)

    proyecto = db.relationship("Proyecto", backref=db.backref(
        "cartas", lazy=True, order_by="CartaIA.creado.desc()"))
