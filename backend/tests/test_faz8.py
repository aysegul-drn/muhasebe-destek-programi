"""FAZ 8 doğrulama testleri: OTP-1 -> OTP-2 zinciri, durum makinesi geçişleri ve çift onay olmadan aktarım yasağı."""
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import config as C, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, OtpCode, Transfer, YevmiyeFisi, YevmiyeSatir
from app.services import otp


def _setup(tmp_path, monkeypatch):
    sftp_dir, exp_dir = tmp_path / "sftp_sim", tmp_path / "exports"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "EXPORT_DIR", exp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")

    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)

    sent = {}
    orig_issue = otp.issue

    def _cap(db, tid, stage):
        c = orig_issue(db, tid, stage)
        sent[stage] = c
        return c

    monkeypatch.setattr(otp, "issue", _cap)

    with Session() as db:
        c = Cari(kod="C01", unvan="Zincir Ltd.", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="FAT-8", cari_id=c.id, tarih=date(2026, 2, 1),
                      ara_toplam=Decimal("200.00"), kdv=Decimal("40.00"), toplam=Decimal("240.00")))
        db.add(YevmiyeFisi(fis_no="FIS-8", tarih=date(2026, 2, 1), satirlar=[
            YevmiyeSatir(hesap_kodu="120", borc=Decimal("240.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("240.00")),
        ]))
        db.commit()
    return Session, sent, exp_dir


def test_faz8_otp2_chain_and_state_machine(tmp_path, monkeypatch):
    Session, sent, exp_dir = _setup(tmp_path, monkeypatch)

    with Session() as db:
        # 1) prepare -> OTP1_PENDING; OTP-2 henuz uretilmez, Excel yazilmaz
        p = transfer.prepare(db, "admin", "127.0.0.1")
        tid = p["id"]
        assert p["status"] == "OTP1_PENDING" and p["stage"] == 1 and p["excel_ready"] is False
        assert 1 in sent and 2 not in sent
        assert db.scalars(select(OtpCode).where(OtpCode.transfer_id == tid, OtpCode.stage == 2)).all() == []
        assert not exp_dir.exists() or list(exp_dir.iterdir()) == []

        # 2) OTP-1 dogrulaninca OTP-2 uretilir, durum OTP2_PENDING olur; Excel HALA yazilmaz
        v1 = transfer.verify(db, tid, "admin", "127.0.0.1", sent[1])
        assert v1["status"] == "OTP2_PENDING" and v1["stage"] == 2 and v1["excel_ready"] is False
        assert 2 in sent
        assert db.scalar(select(Cari.is_transferred)) == 0
        assert not exp_dir.exists() or list(exp_dir.iterdir()) == []

        # 3) OTP-1 kodu OTP-2 asamasinda tekrar kullanilamaz (farkli stage HMAC + kullanilmis)
        if sent[1] != sent[2]:
            with pytest.raises(HTTPException) as exc:
                transfer.verify(db, tid, "admin", "127.0.0.1", sent[1])
            assert exc.value.status_code == 401 and exc.value.detail["code"] == "OTP_WRONG"

        # 4) Baska kullanici bu aktarimi dogrulayamaz (404)
        with pytest.raises(HTTPException) as exc_other:
            transfer.verify(db, tid, "saldirgan", "10.0.0.9", sent[2])
        assert exc_other.value.status_code == 404

        # 5) OTP-2 dogrulaninca COMPLETED olur, Excel uretilir ve kayitlar aktarilmis isaretlenir
        v2 = transfer.verify(db, tid, "admin", "127.0.0.1", sent[2])
        assert v2["status"] == "COMPLETED" and v2["stage"] == 0 and v2["excel_ready"] is True
        assert db.scalar(select(Cari.is_transferred)) == 1
        assert len(list(exp_dir.glob("*.xlsx"))) == 1

        # Audit zincirinde sirayla OTP1_OK -> OTP2_SENT -> OTP2_OK -> COMPLETED yer alir
        actions = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.transfer_id == tid).order_by(AuditLog.id)).all()]
        assert actions.index("OTP1_OK") < actions.index("OTP2_SENT") < actions.index("OTP2_OK") < actions.index("COMPLETED")

        # 6) Tamamlanmis aktarimda tekrar verify -> 409 BAD_STATE
        with pytest.raises(HTTPException) as exc_done:
            transfer.verify(db, tid, "admin", "127.0.0.1", sent[2])
        assert exc_done.value.status_code == 409 and exc_done.value.detail["code"] == "BAD_STATE"
