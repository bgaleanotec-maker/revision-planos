# Flujo de Revision de Planos — BPMN 2.0

Aplicacion Flask que implementa el proceso documentado de **revision, aprobacion,
auditoria y entrega de planos** (24 pasos, 4 gateways de decision, bucle ciclico
de revision/correccion) con trazabilidad completa y asistente IA (Gemini).

## Funcionalidades

- **Motor de flujo BPMN 2.0** (`app/motor.py`): maquina de estados pura con los
  10 estados del proceso, transiciones con guardas por rol y gateways del
  documento oficial (observaciones si/no, cumple norma si/no, auditoria si/no).
- **Login con roles**: administrador, revisor tecnico, constructor/disenador y
  auditoria. Cada rol solo ve las acciones de su carril.
- **Checklist documental de recepcion**: planimetria (plantas, isometricos,
  detalles, alzados, cortes) y documentacion (especificaciones, memorias,
  manuales, disponibilidad, licencia y carta estructural cuando aplique).
  El checklist incompleto deja la aprobacion C4C "en tramite".
- **Revisiones versionadas** (R1, R2, ...) con observaciones por severidad,
  bitacora de trazabilidad de cada transicion y plazo de devolucion en dias
  habiles parametrizable (7 por defecto).
- **IA Gemini** (API key configurable en /admin/configuracion): analisis de
  observaciones, carta de devolucion, carta de aprobacion y resumen ejecutivo.
- **Diagrama BPMN 2.0 interactivo** (/bpmn): swimlanes por rol, tooltips,
  gateways y contadores vivos de proyectos por actividad.

## Usuarios de prueba

| Rol | Correo | Contrasena |
|---|---|---|
| Administrador | admin@planos.com | Admin2026! |
| Revisor tecnico | revisor@planos.com | Revisor2026! |
| Constructor | constructor@planos.com | Constructor2026! |
| Auditoria | auditor@planos.com | Auditor2026! |

## Desarrollo local

```bash
pip install -r requirements.txt
python wsgi.py   # http://localhost:5050
```

## Despliegue en Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/bgaleanotec-maker/revision-planos)

Blueprint en `render.yaml`. Variables de entorno:

- `SECRET_KEY` (autogenerada)
- `GEMINI_API_KEY` (opcional; tambien configurable desde la app en Configuracion)
- `GEMINI_MODEL` (por defecto `gemini-2.0-flash`)

La base de datos por defecto es SQLite con datos semilla (usuarios de prueba y
proyecto demo Torre Estacion GS-101). En el plan free de Render el disco es
efimero: cada deploy re-siembra la demo. Para persistencia definir
`DATABASE_URL` (PostgreSQL).
