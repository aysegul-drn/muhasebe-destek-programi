"""FAZ 7-8 - Kriptografik OTP. Kod yalnızca HMAC özeti olarak saklanır; tek kullanımlık, 120 sn."""
import hashlib, hmac, secrets
from datetime import timedelta
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from .. import config as C
from ..models import OtpCode, now

def _h(tid: str, stage: int, code: str) -> str:
    return hmac.new(C.SECRET_KEY.encode(), f"{tid}:{stage}:{code}".encode(), hashlib.sha256).hexdigest()

def issue(db: Session, tid: str, stage: int) -> str:
    db.execute(update(OtpCode).where(OtpCode.transfer_id == tid, OtpCode.stage == stage).values(used=True))
    code = f"{secrets.randbelow(10**6):06d}"
    db.add(OtpCode(transfer_id=tid, stage=stage, code_hash=_h(tid, stage, code), expires_at=now() + timedelta(seconds=C.OTP_TTL_SECONDS)))
    db.flush()
    return code

def current(db: Session, tid: str, stage: int):
    return db.scalars(select(OtpCode).where(OtpCode.transfer_id == tid, OtpCode.stage == stage, OtpCode.used == False)  # noqa: E712
                      .order_by(OtpCode.id.desc())).first()

def check(db: Session, tid: str, stage: int, code: str) -> str:
    """'ok' | 'wrong' | 'expired'  (sabit zamanlı karşılaştırma)"""
    o = current(db, tid, stage)
    if not o or o.expires_at <= now():
        return "expired"
    if hmac.compare_digest(o.code_hash, _h(tid, stage, code.strip())):
        o.used = True
        db.flush()
        return "ok"
    return "wrong"

def seconds_left(db: Session, tid: str, stage: int) -> int:
    o = current(db, tid, stage)
    return max(0, int((o.expires_at - now()).total_seconds())) if o else 0

def ref(db: Session, tid: str, stage: int) -> str:
    o = db.scalars(select(OtpCode).where(OtpCode.transfer_id == tid, OtpCode.stage == stage).order_by(OtpCode.id.desc())).first()
    return f"otp#{o.id}" if o else "otp#-"
