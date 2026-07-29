import os

from flask import Flask

from .config import Config
from .extensions import db, login_manager


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(os.path.join(os.path.dirname(app.root_path), "instance"), exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from .routes import ALL_BLUEPRINTS
    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    from .motor import ESTADOS
    from .models import ROLES

    @app.context_processor
    def inject_globals():
        return {"ESTADOS": ESTADOS, "ROLES": ROLES}

    with app.app_context():
        db.create_all()
        from .seed import seed
        seed()

    return app
