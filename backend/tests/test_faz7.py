"""FAZ 7 doğrulama testleri: 6 haneli kriptografik OTP, HMAC özet, tek kullanımlık ve zaman atlatmalı 120 sn süre aşımı."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import config as C, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, OtpCode, Transfer, YevmiyeFisi, YevmiyeSatir
from app.services import otp


def _mem_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)


def test_faz7_otp_6digit_hmac_and_single_use():
    Session = _mem_session()
    with Session() as db:
        db.add(Transfer(id="tr-otp-1", user="admin", ip="127.0.0.1", status="OTP1_PENDING"))
        db.flush()

        code = otp.issue(db, "tr-otp-1", 1)
        assert len(code) == 6 and code.isdigit()

        row = db.scalar(select(OtpCode).where(OtpCode.transfer_id == "tr-otp-1"))
        assert len(row.code_hash) == 64
        assert code not in row.code_hash
        assert otp.ref(db, "tr-otp-1", 1) == f"otp#{row.id}"

        wrong = "000000" if code != "000000" else "999999"
        assert otp.check(db, "tr-otp-1", 1, wrong) == "wrong"
        assert otp.check(db, "tr-otp-1", 1, code) == "ok"
        assert row.used is True
        # Tek kullanimlik: ayni kod ikinci kez kabul edilmez
        assert otp.check(db, "tr-otp-1", 1, code) == "expired"


def test_faz7_otp_120s_expiry_by_time_jump(monkeypatch):
    Session = _mem_session()
    t0 = datetime(2026, 2, 1, 12, 0, 0)
    monkeypatch.setattr(otp, "now", lambda: t0)
    monkeypatch.setattr(C, "OTP_TTL_SECONDS", 120)

    with Session() as db:
        db.add(Transfer(id="tr-otp-exp", user="admin", ip="127.0.0.1", status="OTP1_PENDING"))
        db.flush()
        code = otp.issue(db, "tr-otp-exp", 1)

        # 119. saniyede hala gecerli
        monkeypatch.setattr(otp, "now", lambda: t0 + timedelta(seconds=119))
        assert otp.seconds_left(db, "tr-otp-exp", 1) == 1

        # 120. saniyede (ve sonrasi) gecersiz
        monkeypatch.setattr(otp, "now", lambda: t0 + timedelta(seconds=120))
        assert otp.seconds_left(db, "tr-otp-exp", 1) == 0
        assert otp.check(db, "tr-otp-exp", 1, code) == "expired"


def test_faz7_verify_expired_otp1_purges_file_and_hides_code_in_audit(tmp_path, monkeypatch):
    sftp_dir = tmp_path / "sftp_sim"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")
    monkeypatch.setattr(C, "OTP_TTL_SECONDS", 120)

    t0 = datetime(2026, 2, 1, 12, 0, 0)
    monkeypatch.setattr(otp, "now", lambda: t0)
    monkeypatch.setattr(transfer, "now", lambda: t0)

    captured = []
    orig_issue = otp.issue

    def _cap(db, tid, stage):
        c = orig_issue(db, tid, stage)
        captured.append(c)
        return c

    monkeypatch.setattr(otp, "issue", _cap)

    Session = _mem_session()
    with Session() as db:
        c = Cari(kod="C1", unvan="Firma", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="F1", cari_id=c.id, tarih=date(2026, 1, 1),
                      ara_toplam=Decimal("10.00"), kdv=Decimal("2.00"), toplam=Decimal("12.00")))
        db.add(YevmiyeFisi(fis_no="Y1", tarih=date(2026, 1, 1), satirlar=[
            YevmiyeSatir(hesap_kodu="100", borc=Decimal("12.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("12.00")),
        ]))
        db.commit()

        prep = transfer.prepare(db, "admin", "127.0.0.1")
        tid = prep["id"]
        assert (sftp_dir / f"{tid}.json.gz").exists()

        # Zamanı 121 sn ileri sar (dosya TTL 10 dk dolmadı ama OTP-1 süresi doldu)
        monkeypatch.setattr(otp, "now", lambda: t0 + timedelta(seconds=121))
        monkeypatch.setattr(transfer, "now", lambda: t0 + timedelta(seconds=121))

        with pytest.raises(HTTPException) as exc:
            transfer.verify(db, tid, "admin", "127.0.0.1", captured[0])
        assert exc.value.status_code == 410
        assert exc.value.detail["code"] == "OTP_EXPIRED"

        assert db.get(Transfer, tid).status == "EXPIRED"
        assert not (sftp_dir / f"{tid}.json.gz").exists()
        # Audit log'da düz OTP kodu ASLA bulunmaz, yalnızca otp#<id> bulunur
        logs = db.scalars(select(AuditLog).where(AuditLog.transfer_id == tid)).all()
        assert any("otp#" in l.detail for l in logs)
        assert all(captured[0] not in l.detail for l in logs)
