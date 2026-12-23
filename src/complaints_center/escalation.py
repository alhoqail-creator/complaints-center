"""Escalation engine for delayed complaints (2 levels) and e-mail template rendering."""
import datetime as dt
from flask import g
from .db import get_db
from . import calc

_last_run = {"t": None}


def run_checks(force=False):
    """Create escalations for delayed open complaints; auto-close ones that are no longer delayed. Returns number created."""
    now = dt.datetime.now()
    if not force and _last_run["t"] and (now - _last_run["t"]).total_seconds() < 60:
        return 0
    _last_run["t"] = now
    s = calc.settings()
    if s.get("esc_enabled", "1") != "1":
        return 0
    db = get_db()
    l1, l2 = calc.sf("esc_gen_l1_days", 3), calc.sf("esc_gen_l2_days", 5)
    cst_level = int(calc.sf("esc_cst_level", 2))
    created = 0
    stamp = now.isoformat(timespec="seconds")
    wanted = set()

    def ensure(entity, rid, ref, level, owner, wd, sla, reason):
        nonlocal created
        wanted.add((entity, rid, level))
        ex = db.execute("SELECT id, status FROM escalations WHERE entity=? AND record_id=? AND level=?", (entity, rid, level)).fetchone()
        if ex:
            db.execute("UPDATE escalations SET wd=?, ref=?, owner=? WHERE id=?", (wd, ref, owner, ex["id"]))
            if ex["status"] == "Closed" and "auto" in (db.execute("SELECT notes FROM escalations WHERE id=?", (ex["id"],)).fetchone()["notes"] or ""):
                db.execute("UPDATE escalations SET status='Open', updated_at=?, notes='' WHERE id=?", (stamp, ex["id"]))
        else:
            db.execute("INSERT INTO escalations(entity, record_id, ref, level, owner, wd, sla, reason, status, created_at, updated_at) "
                       "VALUES (?,?,?,?,?,?,?,?, 'Open', ?, ?)", (entity, rid, ref, level, owner, wd, sla, reason, stamp, stamp))
            created += 1

    for r in calc.load_general():
        if r["_resolved"] == "Yes" or r["_wd"] is None:
            continue
        if r["_wd"] > l1:
            ensure("general", r["id"], r.get("sr_number"), 1, r.get("owner"), r["_wd"], l1, f"Open {r['_wd']:.0f} WD > {l1:.0f} WD (employee SLA)")
        if r["_wd"] > l2:
            ensure("general", r["id"], r.get("sr_number"), 2, r.get("owner"), r["_wd"], l2, f"Open {r['_wd']:.0f} WD > {l2:.0f} WD (overall SLA)")
    for r in calc.load_cst():
        if r["_open"] and r["_remaining"] is not None and r["_remaining"] < 0:
            ensure("cst", r["id"], r.get("cst_number"), cst_level, r.get("owner"), r["_e2e"], r["_target"],
                   f"CST case overdue: {r['_e2e']:.0f} WD > target {r['_target']:.0f} WD")
    # auto-close escalations whose complaint is resolved / no longer delayed
    for ex in db.execute("SELECT id, entity, record_id, level FROM escalations WHERE status<>'Closed'").fetchall():
        if (ex["entity"], ex["record_id"], ex["level"]) not in wanted:
            db.execute("UPDATE escalations SET status='Closed', updated_at=?, updated_by='system', notes='auto-closed: complaint resolved' WHERE id=?",
                       (stamp, ex["id"]))
    db.commit()
    return created


def visible_escalations(user, status=None):
    db = get_db()
    q = "SELECT * FROM escalations"
    args = []
    if status == "active":
        q += " WHERE status<>'Closed'"
    elif status:
        q += " WHERE status=?"; args.append(status)
    q += " ORDER BY (status='Closed'), level DESC, wd DESC"
    rows = [dict(r) for r in db.execute(q, args)]
    own = calc.scope_owner(user)
    if own:
        rows = [r for r in rows if (r["owner"] or "").lower() == own]
    return rows


class _Safe(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def render_email(esc, lang="en"):
    db = get_db()
    s = calc.settings()
    if esc["entity"] == "general":
        rec = db.execute("SELECT * FROM general WHERE id=?", (esc["record_id"],)).fetchone()
        rec = calc.enrich_general(rec) if rec else {}
        opened = rec.get("opened") or ""
        classification, cust, status, desc = rec.get("sr_classification"), rec.get("customer_id"), rec.get("status"), rec.get("description")
        kind = "general" if lang == "en" else "عامة"
    else:
        rec = db.execute("SELECT * FROM cst WHERE id=?", (esc["record_id"],)).fetchone()
        rec = calc.enrich_cst(rec) if rec else {}
        opened = rec.get("creation_date") or ""
        classification, cust, status, desc = rec.get("complaint_type"), rec.get("customer_id"), rec.get("status"), rec.get("escalation_reason")
        kind = "CST" if lang == "en" else "الهيئة"
    lvl = esc["level"]
    owner_row = calc.team_map().get((esc.get("owner") or "").lower(), {})
    to_name, to_email = s.get(f"esc_l{lvl}_name", ""), s.get(f"esc_l{lvl}_email", "")
    cc = []
    if s.get("esc_cc_owner", "1") == "1" and owner_row.get("email"):
        cc.append(owner_row["email"])
    if lvl == 2 and s.get("esc_l1_email"):
        cc.append(s["esc_l1_email"])
    u = g.get("user") or {}
    data = _Safe(level=lvl, ref=esc.get("ref") or "", kind=kind, wd=f'{esc.get("wd") or 0:.0f}', sla=f'{esc.get("sla") or 0:.0f}',
                 owner=esc.get("owner") or "", owner_name=owner_row.get("full_name", esc.get("owner") or ""), opened=opened,
                 classification=classification or "-", customer_id=cust or "-", status=status or "-", description=(desc or "-")[:600],
                 recipient_name=to_name, sender_name=u.get("full_name") or u.get("username", ""))
    subj = s.get(f"email_subject_{lang}", "").format_map(data)
    body = s.get(f"email_body_{lang}", "").format_map(data)
    return dict(to=to_email, to_name=to_name, cc="; ".join(cc), subject=subj, body=body)
