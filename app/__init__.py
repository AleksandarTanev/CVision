from flask import Flask


def create_app(config=None):
    app = Flask(__name__)

    if config:
        app.config.update(config)

    from app.main import bp as main_bp
    app.register_blueprint(main_bp)

    return app
