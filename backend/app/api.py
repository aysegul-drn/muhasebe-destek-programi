from pathlib import Path
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import config as C, seed as S, transfer as T
from .database import get_db
from .models import AuditLog, Notification, PhaseProgress, Transfer, User, now
from .phases import PHASES
from .security import current_user, make_token, throttle, verify_pw
from .services import audit, delta_sync, excel_engine
from .services.sftp import remote

r = APIRouter(prefix="/api")
ip_of = lambda req: req.client.host if req.client else "?"

class Login(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=128)

class Code(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")

@r.post("/auth/login")
def login(b: Login, req: Request, db: Session = Depends(get_db)):
    throttle(ip_of(req))
    u = db.scalar(select(User).where(User.username == b.username))
    if not u or not verify_pw(b.password, u.salt, u.pw_hash):
        audit.log(db, b.username[:50], ip_of(req), "LOGIN_FAIL"); db.commit()
        raise T.err(401, "BAD_LOGIN", "Kullanıcı adı veya parola hatalı")
    audit.log(db, u.username, ip_of(req), "LOGIN"); db.commit()
    return {"token": make_token(u.username), "user": u.username}

@r.get("/config")
def config():
    return {"env": C.APP_ENV, "otp_ttl": C.OTP_TTL_SECONDS, "file_ttl_min": C.FILE_TTL_MINUTES, "notify": C.NOTIFY_MODE, "sftp": C.SFTP_MODE}

@r.get("/stats")
def stats(db: Session = Depends(get_db), _: str = Depends(current_user)):
    d = delta_sync.get_delta(db)
    ls = delta_sync.last_sync(db)
    return {"pending": {"cari": len(d["cariler"]), "fatura": len(d["faturalar"]), "fis": len(d["fisler"])},
            "total": delta_sync.count(d), "last_sync": ls.isoformat() if ls else None}

@r.post("/transfers")
def start(req: Request, db: Session = Depends(get_db), u: str = Depends(current_user)):
    return T.prepare(db, u, ip_of(req))

@r.get("/transfers")
def list_transfers(db: Session = Depends(get_db), u: str = Depends(current_user)):
    T.expire_stale(db)
    return [T.view(db, t) for t in db.scalars(select(Transfer).where(Transfer.user == u).order_by(Transfer.created_at.desc()).limit(15))]

@r.get("/transfers/{tid}")
def get_transfer(tid: str, db: Session = Depends(get_db), u: str = Depends(current_user)):
    t = db.get(Transfer, tid)
    if not t or t.user != u: raise T.err(404, "NOT_FOUND", "Bulunamadı")
    return T.view(db, t)

@r.post("/transfers/{tid}/verify")
def verify(tid: str, b: Code, req: Request, db: Session = Depends(get_db), u: str = Depends(current_user)):
    return T.verify(db, tid, u, ip_of(req), b.code)

@r.get("/transfers/{tid}/excel")
def excel(tid: str, req: Request, db: Session = Depends(get_db), u: str = Depends(current_user)):
    t = db.get(Transfer, tid)
    if not t or t.user != u or not t.excel_file: raise T.err(404, "NOT_FOUND", "Dosya yok")
    p = (C.EXPORT_DIR / t.excel_file).resolve()
    if C.EXPORT_DIR.resolve() not in p.parents or not p.exists(): raise T.err(404, "NOT_FOUND", "Dosya yok")
    audit.log(db, u, ip_of(req), "EXCEL_DOWNLOAD", tid, t.excel_file); db.commit()
    return FileResponse(p, filename=t.excel_file, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

@r.get("/audit")
def audit_list(limit: int = 100, db: Session = Depends(get_db), _: str = Depends(current_user)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500))).all()
    return {"chain": audit.verify_chain(db), "rows": [{"id": x.id, "ts": x.ts.isoformat(), "user": x.user, "ip": x.ip, "action": x.action,
            "transfer_id": x.transfer_id, "detail": x.detail, "hash": x.hash[:12]} for x in rows]}

@r.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), _: str = Depends(current_user)):
    return audit.chain_report(db)

@r.get("/notifications")
def notifications(after: int = 0, db: Session = Depends(get_db), _: str = Depends(current_user)):
    rows = db.scalars(select(Notification).where(Notification.id > after).order_by(Notification.id).limit(50)).all()
    return [{"id": n.id, "ts": n.ts.isoformat(), "level": n.level, "title": n.title, "body": n.body} for n in rows]

@r.get("/phases")
def phases(db: Session = Depends(get_db), _: str = Depends(current_user)):
    done = {p.phase: p for p in db.scalars(select(PhaseProgress))}
    return [{"n": p["n"], "hafta": p["hafta"], "gun": p["gun"], "baslik": p["baslik"], "kabul": p["kabul"],
             "done": bool(done.get(p["n"]) and done[p["n"]].done)} for p in PHASES]

@r.post("/phases/{n}")
def toggle_phase(n: int, db: Session = Depends(get_db), _: str = Depends(current_user)):
    if not 1 <= n <= 18: raise T.err(404, "NOT_FOUND", "Faz yok")
    p = db.get(PhaseProgress, n) or PhaseProgress(phase=n, done=False)
    p.done = not p.done; p.done_at = now() if p.done else None
    db.add(p); db.commit()
    return {"n": n, "done": p.done}

# ---------------- dev / pentest simülasyonu (yalnızca APP_ENV=dev) ----------------
@r.post("/dev/{action}")
def dev(action: str, tid: str = "", db: Session = Depends(get_db), _: str = Depends(current_user)):
    if C.APP_ENV != "dev": raise T.err(404, "NOT_FOUND", "Yok")
    if action == "new-data": S.add_demo(db)
    elif action == "unbalanced": S.add_unbalanced(db)
    elif action == "fail-excel": excel_engine.SIM["fail_once"] = True
    elif action == "tamper":
        t = db.get(Transfer, tid)
        if not t or not t.remote_name: raise T.err(404, "NOT_FOUND", "Aktarım/dosya yok")
        remote.tamper(t.remote_name)
    else: raise T.err(404, "NOT_FOUND", "Bilinmeyen eylem")
    return {"ok": True, "action": action}
