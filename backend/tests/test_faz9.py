"""FAZ 9 doğrulama testleri: 3 hatalı OTP -> 15 dk kilit + dosya imha + bildirim (console ve Telegram maskeleme)."""
import json
import urllib.request
from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import config as C, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, Notification, Transfer, YevmiyeFisi, YevmiyeSatir
from app.services import notifier, otp


def _mem_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)


def test_faz9_bruteforce_3_attempts_locks_15min_purges_and_notifies(tmp_path, monkeypatch):
    sftp_dir = tmp_path / "sftp_sim"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")
    monkeypatch.setattr(C, "MAX_ATTEMPTS", 3)
    monkeypatch.setattr(C, "LOCK_MINUTES", 15)

    t0 = datetime(2026, 2, 10, 9, 0, 0)
    monkeypatch.setattr(transfer, "now", lambda: t0)
    monkeypatch.setattr(otp, "now", lambda: t0)

    Session = _mem_session()
    with Session() as db:
        c = Cari(kod="C9", unvan="Guvenlik A.S.", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="FAT-9", cari_id=c.id, tarih=date(2026, 2, 1),
                      ara_toplam=Decimal("100.00"), kdv=Decimal("20.00"), toplam=Decimal("120.00")))
        db.add(YevmiyeFisi(fis_no="FIS-9", tarih=date(2026, 2, 1), satirlar=[
            YevmiyeSatir(hesap_kodu="100", borc=Decimal("120.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("120.00")),
        ]))
        db.commit()

        prep = transfer.prepare(db, "admin", "10.0.0.5")
        tid = prep["id"]
        remote_file = sftp_dir / f"{tid}.json.gz"
        assert remote_file.exists()

        # 1. ve 2. hatali deneme -> 401, kalan deneme azalir, dosya henuz durur
        for expected_left in (2, 1):
            with pytest.raises(HTTPException) as exc:
                transfer.verify(db, tid, "admin", "10.0.0.5", "wrong0")
            assert exc.value.status_code == 401
            assert exc.value.detail["code"] == "OTP_WRONG"
            assert exc.value.detail["remaining_attempts"] == expected_left
            assert remote_file.exists()

        # 3. hatali deneme -> 423 LOCKED, 15 dk kilit, dosya imha, danger bildirimi + audit
        with pytest.raises(HTTPException) as exc_lock:
            transfer.verify(db, tid, "admin", "10.0.0.5", "wrong0")
        assert exc_lock.value.status_code == 423
        assert exc_lock.value.detail["code"] == "LOCKED"

        row = db.get(Transfer, tid)
        assert row.status == "LOCKED"
        assert row.locked_until == t0 + timedelta(minutes=15)
        assert not remote_file.exists()

        danger_notifs = db.scalars(select(Notification).where(Notification.level == "danger")).all()
        assert any("10.0.0.5" in n.body and "15 dk" in n.body for n in danger_notifs)
        lock_audits = db.scalars(select(AuditLog).where(AuditLog.transfer_id == tid, AuditLog.action == "LOCKED")).all()
        assert len(lock_audits) == 1

        # Kilit suresince yeni aktarim da dogrulama da 423 doner
        with pytest.raises(HTTPException) as exc_prep:
            transfer.prepare(db, "admin", "10.0.0.5")
        assert exc_prep.value.status_code == 423

        with pytest.raises(HTTPException) as exc_ver:
            transfer.verify(db, tid, "admin", "10.0.0.5", "123456")
        assert exc_ver.value.status_code == 423

        # 15 dk + 1 sn sonra kilit kalkar, yeni aktarim baslatilabilir
        t_after = t0 + timedelta(minutes=15, seconds=1)
        monkeypatch.setattr(transfer, "now", lambda: t_after)
        monkeypatch.setattr(otp, "now", lambda: t_after)
        prep2 = transfer.prepare(db, "admin", "10.0.0.5")
        assert prep2["status"] == "OTP1_PENDING"


def test_faz9_notifier_telegram_masks_db_and_hides_token(monkeypatch, capsys):
    sent_reqs = []

    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return b'{"ok":true}'

    def _fake_urlopen(req, timeout=5):
        sent_reqs.append((req.full_url, json.loads(req.data.decode("utf-8")), timeout))
        return _Resp()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(C, "NOTIFY_MODE", "telegram")
    monkeypatch.setattr(C, "TELEGRAM_BOT_TOKEN", "SECRET-BOT-TOKEN-XYZ")
    monkeypatch.setattr(C, "TELEGRAM_CHAT_ID", "998877")

    Session = _mem_session()
    with Session() as db:
        notifier.send(db, "OTP-1", "Kod: {code}", "otp", secret="654321")
        db.commit()

        assert len(sent_reqs) == 1
        url, body, timeout = sent_reqs[0]
        assert url.endswith("/sendMessage") and timeout == 5
        assert body["chat_id"] == "998877" and "654321" in body["text"]

        # Telegram modunda DB'deki bildirimde duz OTP maskelenir
        stored = db.scalar(select(Notification))
        assert "654321" not in stored.body
        assert "••••••" in stored.body

        # Ag hatasinda token loglara sizmaz
        def _boom(*a, **kw): raise RuntimeError("SECRET-BOT-TOKEN-XYZ baglanti hatasi")
        monkeypatch.setattr(urllib.request, "urlopen", _boom)
        notifier.send(db, "Uyari", "Test", "danger")
        out = capsys.readouterr().out
        assert "SECRET-BOT-TOKEN-XYZ" not in out
