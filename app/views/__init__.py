"""HTTP routes, split by feature block."""

from flask import Flask, render_template


def register_views(app: Flask) -> None:
    from .projects import bp as projects_bp
    from .requirements import bp as requirements_bp
    from .sprints import bp as sprints_bp
    from .testcases import bp as testcases_bp

    app.register_blueprint(projects_bp)
    app.register_blueprint(requirements_bp)
    app.register_blueprint(testcases_bp)
    app.register_blueprint(sprints_bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    def http_error(error):
        return render_template("error.html", error=error), error.code
