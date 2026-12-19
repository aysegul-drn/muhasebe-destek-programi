"""Aktarım orkestrasyonu: prepare -> OTP-1 -> OTP-2 -> execute (hash, Excel, rollback, purge, audit)."""
import uuid
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import config as C
from .models import Transfer, now
from .services import audit, delta_sync, excel_engine, notifier, otp, packer, validator
from .services.sftp import remote

def err(status: int, code: str, message: str, **extra):
    return HTTPException(status, {"code": code, "message": message, **extra})

def active_lock(db: Session, user: str):
    t = db.scalar(select(Transfer.locked_until).where(Transfer.user == user, Transfer.locked_until > now()).order_by(Transfer.locked_until.desc()))
    return t

def _purge(t: Transfer):
    if t.remote_name:
        try: remote.delete(t.remote_name)
        except Exception: pass

def expire_stale(db: Session) -> int:
    """TTL dolan bekleyen aktarımları EXPIRED yapar (arka plan döngüsü çağırır)."""
    rows = db.scalars(select(Transfer).where(Transfer.status.in_(("OTP1_PENDING", "OTP2_PENDING")), Transfer.expires_at < now())).all()
    for t in rows:
        t.status, t.error = "EXPIRED", "Dosya TTL süresi doldu"
        _purge(t); audit.log(db, t.user, t.ip, "EXPIRED", t.id, "TTL doldu, dosya imha edildi")
    if rows: db.commit()
    return len(rows)

def view(db: Session, t: Transfer) -> dict:
    stage = 1 if t.status == "OTP1_PENDING" else 2 if t.status == "OTP2_PENDING" else 0
    return {"id": t.id, "status": t.status, "stage": stage, "record_count": t.record_count, "sha256": t.sha256,
            "created_at": t.created_at.isoformat(), "expires_at": t.expires_at.isoformat() if t.expires_at else None,
            "otp_seconds_left": otp.seconds_left(db, t.id, stage) if stage else 0,
            "remaining_attempts": max(0, C.MAX_ATTEMPTS - t.failed_attempts),
            "locked_until": t.locked_until.isoformat() if t.locked_until else None,
            "error": t.error, "excel_ready": bool(t.excel_file)}

# ---------------------------------------------------------------- hazırlık
def prepare(db: Session, user: str, ip: str) -> dict:
    expire_stale(db)
    lk = active_lock(db, user)
    if lk:
        raise err(423, "LOCKED", "Oturum kilitli (brute-force koruması).", locked_until=lk.isoformat())
    payload = delta_sync.get_delta(db)
    n = delta_sync.count(payload)
    if n == 0:
        return {"status": "NO_DATA", "record_count": 0}
    tid = str(uuid.uuid4())
    try:
        validator.validate_payload(payload)
    except validator.ValidationFailed as e:
        db.add(Transfer(id=tid, user=user, ip=ip, status="REJECTED", record_count=n, error=str(e)[:500]))
        db.flush()
        audit.log(db, user, ip, "REJECTED", tid, f"{e.kind}: {'; '.join(e.errors[:5])}")
        notifier.send(db, "⚠️ Aktarım durduruldu", f"{e.kind}: {e.errors[0]}", "danger")
        db.commit()
        raise err(422, e.kind, "Doğrulama başarısız, aktarım otomatik durduruldu.", errors=e.errors[:10], transfer_id=tid)
    gz, digest = packer.pack(payload)
    name = f"{tid}.json.gz"
    try:
        remote.upload(name, gz)
    except Exception as ex:
        raise err(502, "SFTP_ERROR", f"SFTP yükleme hatası: {type(ex).__name__}")
    t = Transfer(id=tid, user=user, ip=ip, status="OTP1_PENDING", record_count=n, sha256=digest, remote_name=name,
                 expires_at=now() + timedelta(minutes=C.FILE_TTL_MINUTES))
    db.add(t); db.flush()
    code = otp.issue(db, tid, 1)
    audit.log(db, user, ip, "PREPARED", tid, f"{n} kayıt, {len(gz)} bayt gzip, sha256={digest[:12]}…, {otp.ref(db, tid, 1)} gönderildi")
    notifier.send(db, "🔐 OTP-1", f"Aktarım onay kodu: {{code}} ({C.OTP_TTL_SECONDS} sn geçerli)", "otp", secret=code)
    db.commit()
    return view(db, t)

# ---------------------------------------------------------------- doğrulama
def verify(db: Session, tid: str, user: str, ip: str, code: str) -> dict:
    t = db.get(Transfer, tid)
    if not t or t.user != user:
        raise err(404, "NOT_FOUND", "Aktarım bulunamadı")
    if t.locked_until and t.locked_until > now():
        raise err(423, "LOCKED", "Oturum ve dosya kilitli.", locked_until=t.locked_until.isoformat())
    if t.status not in ("OTP1_PENDING", "OTP2_PENDING"):
        raise err(409, "BAD_STATE", f"Aktarım durumu uygun değil: {t.status}")
    if t.expires_at and t.expires_at < now():
        expire_stale(db)
        raise err(410, "EXPIRED", "Dosya süresi doldu, yeni aktarım başlatın.")
    stage = 1 if t.status == "OTP1_PENDING" else 2
    res = otp.check(db, tid, stage, code)
    ref = otp.ref(db, tid, stage)
    if res == "expired":
        t.status, t.error = "EXPIRED", f"OTP-{stage} süresi doldu"
        _purge(t); audit.log(db, user, ip, "OTP_EXPIRED", tid, f"{ref} süresi doldu")
        notifier.send(db, "⌛ Süre doldu", f"OTP-{stage} süresi doldu, aktarım iptal.", "danger")
        db.commit()
        raise err(410, "OTP_EXPIRED", "OTP süresi doldu, yeni aktarım başlatın.")
    if res == "wrong":
        t.failed_attempts += 1
        left = C.MAX_ATTEMPTS - t.failed_attempts
        audit.log(db, user, ip, "OTP_WRONG", tid, f"{ref} hatalı deneme ({t.failed_attempts}/{C.MAX_ATTEMPTS})")
        if left <= 0:
            t.status, t.locked_until = "LOCKED", now() + timedelta(minutes=C.LOCK_MINUTES)
            t.error = "3 hatalı OTP: oturum ve dosya kilitlendi"
            _purge(t)
            audit.log(db, user, ip, "LOCKED", tid, f"{C.LOCK_MINUTES} dk kilit, dosya imha edildi")
            notifier.send(db, "🚨 Güvenlik ihlali", f"3 hatalı OTP! {C.LOCK_MINUTES} dk kilitlendi. IP: {ip}", "danger")
            db.commit()
            raise err(423, "LOCKED", f"3 hatalı deneme: {C.LOCK_MINUTES} dk kilitlendi.", locked_until=t.locked_until.isoformat())
        db.commit()
        raise err(401, "OTP_WRONG", "Hatalı kod.", remaining_attempts=left)
    # ok
    audit.log(db, user, ip, f"OTP{stage}_OK", tid, f"{ref} doğrulandı")
    if stage == 1:
        c2 = otp.issue(db, tid, 2); t.status = "OTP2_PENDING"
        audit.log(db, user, ip, "OTP2_SENT", tid, f"{otp.ref(db, tid, 2)} gönderildi")
        notifier.send(db, "🔐 OTP-2", f"İkinci güvenlik kodu: {{code}} ({C.OTP_TTL_SECONDS} sn geçerli)", "otp", secret=c2)
        db.commit()
        return view(db, t)
    db.commit()   # OTP-2 onayı ve audit kalıcı; sonraki rollback bunları silmesin
    return _execute(db, t, user, ip)

# ---------------------------------------------------------------- aktarım
def _fail(db: Session, tid: str, user: str, ip: str, code: str, msg: str):
    db.rollback()
    t = db.get(Transfer, tid)
    t.status, t.error = "FAILED", msg[:500]
    _purge(t)
    audit.log(db, user, ip, "FAILED", tid, f"{code}: {msg}"[:900])
    notifier.send(db, "🚨 Aktarım başarısız", f"{code}: {msg}", "danger")
    db.commit()
    return err(409 if code == "HASH_MISMATCH" else 500, code, msg)

def _execute(db: Session, t: Transfer, user: str, ip: str) -> dict:
    tid = t.id
    try:
        gz = remote.download(t.remote_name)
        payload = packer.unpack(gz, t.sha256)                   # Faz 10: hash doğrulama
    except packer.HashMismatch as e:
        raise _fail(db, tid, user, ip, "HASH_MISMATCH", str(e))
    except Exception as e:
        raise _fail(db, tid, user, ip, "DOWNLOAD_ERROR", f"{type(e).__name__}")
    try:
        validator.validate_payload(payload)                      # derinlemesine savunma
        delta_sync.mark_transferred(db, payload)                 # transaction içinde
        db.flush()
        fname = f"aktarim_{now():%Y%m%d_%H%M%S}_{tid[:8]}.xlsx"
        excel_engine.write(payload, {"id": tid, "count": t.record_count, "sha256": t.sha256, "at": now().isoformat(timespec="seconds")},
                           C.EXPORT_DIR, fname)
        t.status, t.completed_at, t.excel_file = "COMPLETED", now(), fname
        audit.log(db, user, ip, "COMPLETED", tid, f"{t.record_count} kayıt Excel'e aktarıldı ({fname}); OTP: {otp.ref(db, tid, 1)}, {otp.ref(db, tid, 2)}")
        notifier.send(db, "✅ Aktarım tamamlandı", f"{t.record_count} kayıt Excel'e aktarıldı.", "success")
        db.commit()
    except Exception as e:                                       # Faz 12: ROLLBACK
        raise _fail(db, tid, user, ip, "ROLLBACK", f"Excel yazma hatası, SQL kayıtları geri alındı ({type(e).__name__})")
    _purge(db.get(Transfer, tid))                                # Faz 5: Auto-Purge
    return view(db, db.get(Transfer, tid))
