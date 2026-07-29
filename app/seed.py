"""Datos semilla: usuarios de prueba y proyecto demo Torre Estacion (plano GS-101)."""

from datetime import datetime, timedelta

from .extensions import db
from .models import User, Setting, Proyecto, Documento, Revision, Observacion, Evento
from .motor import CATEGORIAS_DOCUMENTOS

USUARIOS_DEMO = [
    ("admin@planos.com", "Administrador General", "admin", "Admin2026!"),
    ("revisor@planos.com", "Oscar Mosquera (Revisor)", "revisor", "Revisor2026!"),
    ("constructor@planos.com", "Julio Rodriguez (Constructor)", "constructor", "Constructor2026!"),
    ("auditor@planos.com", "Auditoria Interna", "auditor", "Auditor2026!"),
]


def seed():
    if User.query.first():
        return
    for email, nombre, rol, pwd in USUARIOS_DEMO:
        u = User(email=email, nombre=nombre, rol=rol)
        u.set_password(pwd)
        db.session.add(u)

    Setting.set("plazo_devolucion_dias", "7")

    # Proyecto demo en pleno bucle de revision, como el caso Torre Estacion del documento.
    p = Proyecto(
        nombre="Torre Estacion", codigo="GS-101",
        cliente="Constructora Estacion S.A.S.",
        responsable="Oscar Mosquera", disenador="Julio Rodriguez",
        estado="EN_CORRECCION",
        fecha_limite=(datetime.utcnow() + timedelta(days=9)).date(),
    )
    db.session.add(p)
    db.session.flush()

    for cat, items in CATEGORIAS_DOCUMENTOS.items():
        for i, item in enumerate(items):
            requerido = "cuando aplique" not in item
            db.session.add(Documento(
                proyecto_id=p.id, categoria=cat, nombre=item,
                requerido=requerido, recibido=requerido and i < 4,
            ))

    r1 = Revision(proyecto_id=p.id, numero=1, autor="Julio Rodriguez",
                  comentario="Version inicial del paquete de planos")
    r2 = Revision(proyecto_id=p.id, numero=2, autor="Julio Rodriguez",
                  comentario="Correccion de cotas y convenciones")
    db.session.add_all([r1, r2])
    db.session.flush()

    db.session.add_all([
        Observacion(revision_id=r1.id, texto="Cotas de la planta tipo no coinciden con el corte A-A.",
                    severidad="alta", estado="cerrada", cerrado_en=datetime.utcnow()),
        Observacion(revision_id=r1.id, texto="Falta rotulo con codigo del proyecto en isometricos.",
                    severidad="media", estado="cerrada", cerrado_en=datetime.utcnow()),
        Observacion(revision_id=r2.id, texto="Especificaciones tecnicas sin numeral de norma NSR-10 aplicable.",
                    severidad="alta"),
        Observacion(revision_id=r2.id, texto="Memoria de calculo desactualizada frente a la planta estructural R2.",
                    severidad="media"),
    ])

    eventos = [
        ("crear_proyecto", "", "RECEPCION", "Paquete documental recibido y carpetas organizadas"),
        ("iniciar_revision", "RECEPCION", "EN_REVISION", "Primera revision tecnica iniciada"),
        ("devolver", "EN_REVISION", "EN_CORRECCION", "R1 devuelta con 2 observaciones"),
        ("entregar_correccion", "EN_CORRECCION", "EN_REVISION", "R2 entregada por el constructor"),
        ("devolver", "EN_REVISION", "EN_CORRECCION", "R2 devuelta con 2 observaciones. Plazo 7 dias habiles"),
    ]
    base = datetime.utcnow() - timedelta(days=12)
    for i, (accion, o, d, det) in enumerate(eventos):
        db.session.add(Evento(proyecto_id=p.id, usuario="Oscar Mosquera", accion=accion,
                              estado_origen=o, estado_destino=d, detalle=det,
                              creado=base + timedelta(days=i * 2)))

    # Segundo proyecto ya entregado, para que el dashboard muestre el ciclo completo.
    p2 = Proyecto(
        nombre="Centro Logistico Norte", codigo="CLN-204",
        cliente="Inversiones CLN", responsable="Oscar Mosquera",
        disenador="Estudio DAR", estado="CERRADO",
        creado=datetime.utcnow() - timedelta(days=36),
        codigo_oficial="CLN-204-APR",
        sellado_en=datetime.utcnow() - timedelta(days=20),
        entregado_en=datetime.utcnow() - timedelta(days=15),
    )
    db.session.add(p2)
    db.session.flush()
    for cat, items in CATEGORIAS_DOCUMENTOS.items():
        for item in items:
            db.session.add(Documento(proyecto_id=p2.id, categoria=cat, nombre=item,
                                     requerido="cuando aplique" not in item, recibido=True))
    db.session.add(Revision(proyecto_id=p2.id, numero=1, autor="Estudio DAR",
                            comentario="Version unica aprobada sin observaciones"))
    db.session.add(Evento(proyecto_id=p2.id, usuario="Auditoria Interna", accion="cerrar",
                          estado_origen="ENTREGA_CLIENTE", estado_destino="CERRADO",
                          detalle="Expediente cerrado con trazabilidad completa",
                          creado=datetime.utcnow() - timedelta(days=15)))

    # Proyectos adicionales repartidos por el pipeline para la vista dinamica.
    extras = [
        ("Conjunto Mirador de la Sabana", "MS-310", "Urbanizadora Sabana", "EN_REVISION",
         "Estudio Vertice", 1, [("Rotulos sin codigo de proyecto en 3 planchas", "media")]),
        ("Bodega Industrial Occidente", "BIO-118", "Logistica Occidente S.A.", "EN_AUDITORIA",
         "Ingenieria Delta", 3, []),
        ("Clinica San Rafael Fase 2", "CSR-402", "Salud San Rafael", "APROBADO_SELLADO",
         "Arquitectura Vital", 2, []),
    ]
    for nombre, codigo, cliente, estado, disenador, n_revs, obs_list in extras:
        px = Proyecto(nombre=nombre, codigo=codigo, cliente=cliente,
                      responsable="Oscar Mosquera", disenador=disenador, estado=estado,
                      creado=datetime.utcnow() - timedelta(days=6 * n_revs))
        if estado == "APROBADO_SELLADO":
            px.codigo_oficial = f"{codigo}-APR"
            px.sellado_en = datetime.utcnow() - timedelta(days=1)
        db.session.add(px)
        db.session.flush()
        for cat, items in CATEGORIAS_DOCUMENTOS.items():
            for item in items:
                req = "cuando aplique" not in item
                db.session.add(Documento(proyecto_id=px.id, categoria=cat, nombre=item,
                                         requerido=req,
                                         recibido=req and estado != "EN_REVISION"))
        ultima = None
        for n in range(1, n_revs + 1):
            ultima = Revision(proyecto_id=px.id, numero=n, autor=disenador,
                              comentario=f"Revision R{n}",
                              fecha=datetime.utcnow() - timedelta(days=(n_revs - n) * 5))
            db.session.add(ultima)
        db.session.flush()
        for texto, sev in obs_list:
            db.session.add(Observacion(revision_id=ultima.id, texto=texto, severidad=sev))
        db.session.add(Evento(
            proyecto_id=px.id, usuario="Oscar Mosquera", accion="avance_flujo",
            estado_origen="", estado_destino=estado,
            detalle=f"Proyecto en {estado} (datos demo)",
            creado=datetime.utcnow() - timedelta(days=2)))

    db.session.commit()
