import os
from flask import Flask, send_from_directory
from flask_cors import CORS
from app.config import Config
from app.models import db
from app.routes import api_bp


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)

    db.init_app(app)
    app.register_blueprint(api_bp)

    static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static_frontend")
    if os.path.isfile(os.path.join(static_dir, "index.html")):
        @app.route("/", defaults={"path": ""})
        @app.route("/<path:path>")
        def serve_spa(path):
            full_path = os.path.join(static_dir, path)
            if path and os.path.isfile(full_path):
                return send_from_directory(static_dir, path)
            return send_from_directory(static_dir, "index.html")

    return app
