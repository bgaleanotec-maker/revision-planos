from .auth import bp as auth_bp
from .main import bp as main_bp
from .proyectos import bp as proyectos_bp
from .admin import bp as admin_bp
from .ia import bp as ia_bp

ALL_BLUEPRINTS = [auth_bp, main_bp, proyectos_bp, admin_bp, ia_bp]
