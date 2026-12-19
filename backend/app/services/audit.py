"""FAZ 12 - Değiştirilemez denetim izi (SHA-256 hash zinciri). OTP kodları DEĞİL, yalnızca OTP kimlikleri loglanır."""
import hashlib, json
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import AuditLog, now

GENESIS = "0" * 64

def _calc(prev, ts, user, ip, action, tid, detail):
    s = json.dumps([prev, ts.isoformat(), user, ip, action, tid, detail], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(s.encode()).hexdigest()

def log(db: Session, user: str, ip: str, action: str, tid: str = "", detail: str = "") -> AuditLog:
    last = db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    prev, ts = (last.hash if last else GENESIS), now().replace(microsecond=0)
    row = AuditLog(ts=ts, user=user, ip=ip, action=action, transfer_id=tid, detail=detail[:2000], prev_hash=prev,
                   hash=_calc(prev, ts, user, ip, action, tid, detail[:2000]))
    db.add(row); db.flush()
    return row

def verify_chain(db: Session) -> dict:
    prev, n = GENESIS, 0
    for r in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        if r.prev_hash != prev or r.hash != _calc(prev, r.ts, r.user, r.ip, r.action, r.transfer_id, r.detail):
            return {"ok": False, "broken_at": r.id, "checked": n}
        prev, n = r.hash, n + 1
    return {"ok": True, "checked": n}

def chain_report(db: Session) -> dict:
    res = verify_chain(db)
    first = db.scalars(select(AuditLog).order_by(AuditLog.id.asc())).first()
    last = db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    return {
        **res,
        "first_id": first.id if first else None,
        "last_id": last.id if last else None,
        "head_hash": last.hash if last else GENESIS,
        "verified_at": now().replace(microsecond=0).isoformat(),
    }
