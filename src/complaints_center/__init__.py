import os, secrets, datetime as dt, threading, time
from flask import Flask, g, session, render_template, request
from . import db as dbm
from .i18n import translate
from .models import ENTITIES, MODULES, CAL_CODES, LISTS

VERSION = "1.0.0"


def create_app():
    app = Flask(__name__)
    keyfile = os.path.join(dbm.data_dir(), "secret.key")
    if not os.path.exists(keyfile):
        with open(keyfile, "w") as f:
            f.write(secrets.token_hex(32))
    app.secret_key = open(keyfile).read().strip()
    app.config.update(PERMANENT_SESSION_LIFETIME=dt.timedelta(hours=12), MAX_CONTENT_LENGTH=200 * 1024 * 1024,
                      SESSION_COOKIE_NAME="cc_session", SESSION_COOKIE_SAMESITE="Lax")
    dbm.init_db()
    try:
        dbm.auto_backup()
    except Exception:
        pass
    app.teardown_appcontext(dbm.close_db)

    from .auth import bp as auth_bp, load_user, can
    from .crud import bp as crud_bp
    from .views import bp as main_bp
    from .admin import bp as admin_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(crud_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp)

    @app.before_request
    def _before():
        load_user()
        g.lang = session.get("lang") or ((g.user or {}).get("lang")) or "en"

    @app.context_processor
    def _ctx():
        from .calc import settings
        lang = g.get("lang", "en")
        try:
            st = settings()
        except Exception:
            st = {}
        return dict(_=lambda s: translate(s, lang), lang=lang, rtl=(lang == "ar"), can=can, user=g.get("user"), ENTITIES=ENTITIES,
                    MODULES=MODULES, CAL_CODES=CAL_CODES, LISTS=LISTS, app_name=st.get("app_name", "Complaints Center"), version=VERSION,
                    label=lambda f: f["ar"] if lang == "ar" else f["en"], now=dt.datetime.now())

    @app.errorhandler(403)
    def _403(e):
        return render_template("error.html", code=403, msg=translate("You do not have permission for this action.", g.get("lang", "en"))), 403

    @app.errorhandler(404)
    def _404(e):
        return render_template("error.html", code=404, msg="Page not found"), 404

    from .filters import register
    register(app)

    # background escalation checks every 10 minutes
    if not app.config.get("TESTING") and os.environ.get("CC_NO_BG") != "1":
        def loop():
            from .escalation import run_checks
            while True:
                try:
                    with app.app_context():
                        run_checks()
                except Exception:
                    pass
                time.sleep(600)
        threading.Thread(target=loop, daemon=True).start()
    return app
