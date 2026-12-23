import datetime as dt, json
from markupsafe import Markup, escape


def pct(v, d=1):
    if v is None or v == "":
        return "–"
    try:
        return f"{float(v) * 100:.{d}f}%"
    except (TypeError, ValueError):
        return str(v)


def nfmt(v, d=0):
    if v is None or v == "":
        return "–"
    try:
        v = float(v)
        return f"{v:,.{d}f}"
    except (TypeError, ValueError):
        return str(v)


def dfmt(v, with_time=False):
    if v in (None, ""):
        return ""
    if isinstance(v, (dt.date, dt.datetime)):
        d = v
    else:
        s = str(v)
        try:
            d = dt.datetime.fromisoformat(s)
        except ValueError:
            return s
    if with_time and isinstance(d, dt.datetime) and (d.hour or d.minute):
        return d.strftime("%d-%b-%Y %H:%M")
    return d.strftime("%d-%b-%Y")


BADGE = {"Met": "success", "Breached": "danger", "Breached (Open)": "danger", "Within SLA (Open)": "info", "On Time": "success", "Late": "warning",
         "Overdue": "danger", "Open": "secondary", "Completed": "success", "Done": "success", "In Progress": "primary", "Not Started": "secondary",
         "On Hold": "warning", "Cancelled": "dark", "Yes": "danger", "Green": "success", "Amber": "warning", "Red": "danger", "At Risk": "warning",
         "Missed": "danger", "Active": "success", "Planned": "secondary", "Acknowledged": "info", "Email Sent": "primary", "Closed": "success",
         "Exceeds": "success", "Meets": "primary", "Partially Meets": "warning", "Below": "danger", "On target": "success", "Below target": "danger",
         "Pass": "success", "Fail": "danger"}


def badge(v, yes_bad=True):
    if v in (None, ""):
        return ""
    cls = BADGE.get(str(v), "light text-dark")
    if v == "Yes" and not yes_bad:
        cls = "secondary"
    if v == "No":
        cls = "light text-dark"
    return Markup(f'<span class="badge bg-{cls}">{escape(v)}</span>')


def register(app):
    from .calc import to_date
    app.jinja_env.filters.update(todate=to_date, pct=pct, n=nfmt, d=dfmt, badge=badge, tojson_safe=lambda v: Markup(json.dumps(v, default=str)))
