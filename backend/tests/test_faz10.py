"""FAZ 10 doğrulama testleri: SFTP indirme, SHA-256 doğrulama, bozuk byte/tamper -> HASH_MISMATCH, dosya imha ve hata izolasyonu."""
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import config as C, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, Notification, Transfer, YevmiyeFisi, YevmiyeSatir
from app.services import otp, packer
from app.services.sftp import remote


def _setup(tmp_path, monkeypatch):
    sftp_dir, exp_dir = tmp_path / "sftp_sim", tmp_path / "exports"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "EXPORT_DIR", exp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")

    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)

    codes = {}
    orig_issue = otp.issue

    def _cap(db, tid, stage):
        c = orig_issue(db, tid, stage)
        codes[stage] = c
        return c

    monkeypatch.setattr(otp, "issue", _cap)

    with Session() as db:
        c = Cari(kod="C10", unvan="Hash Test A.S.", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="FAT-10", cari_id=c.id, tarih=date(2026, 3, 1),
                      ara_toplam=Decimal("100.00"), kdv=Decimal("20.00"), toplam=Decimal("120.00")))
        db.add(YevmiyeFisi(fis_no="FIS-10", tarih=date(2026, 3, 1), satirlar=[
            YevmiyeSatir(hesap_kodu="120", borc=Decimal("120.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("120.00")),
        ]))
        db.commit()
    return Session, codes, sftp_dir, exp_dir


def test_faz10_packer_corrupted_bytes_rejected():
    payload = {"v": 1, "cariler": [], "faturalar": [], "fisler": []}
    gz, sha = packer.pack(payload)

    # 1) Tek bit bozulmasi
    b1 = bytearray(gz)
    b1[0] ^= 0x01
    with pytest.raises(packer.HashMismatch):
        packer.unpack(bytes(b1), sha)

    # 2) Eksik / kesilmis paket
    with pytest.raises(packer.HashMismatch):
        packer.unpack(gz[:-1], sha)

    # 3) Yanlis beklenen SHA-256
    with pytest.raises(packer.HashMismatch):
        packer.unpack(gz, "0" * 64)


def test_faz10_tampered_sftp_file_triggers_hash_mismatch_and_purge(tmp_path, monkeypatch):
    Session, codes, sftp_dir, exp_dir = _setup(tmp_path, monkeypatch)

    with Session() as db:
        p = transfer.prepare(db, "admin", "127.0.0.1")
        tid = p["id"]
        rname = f"{tid}.json.gz"
        assert (sftp_dir / rname).exists()

        transfer.verify(db, tid, "admin", "127.0.0.1", codes[1])
        # Uzak dosya yolda degistiriliyor (tamper)
        remote.tamper(rname)

        with pytest.raises(HTTPException) as exc:
            transfer.verify(db, tid, "admin", "127.0.0.1", codes[2])
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "HASH_MISMATCH"

        row = db.get(Transfer, tid)
        assert row.status == "FAILED"
        assert not (sftp_dir / rname).exists()                      # bozuk dosya imha edildi
        assert not exp_dir.exists() or list(exp_dir.iterdir()) == []  # Excel yazilmadi
        assert db.scalar(select(Cari.is_transferred)) == 0          # SQL kayitlari degismedi

        audits = db.scalars(select(AuditLog).where(AuditLog.transfer_id == tid, AuditLog.action == "FAILED")).all()
        assert len(audits) == 1 and "HASH_MISMATCH" in audits[0].detail
        notifs = db.scalars(select(Notification).where(Notification.level == "danger")).all()
        assert any("HASH_MISMATCH" in n.body for n in notifs)


def test_faz10_missing_remote_file_fails_without_path_leak(tmp_path, monkeypatch):
    Session, codes, sftp_dir, _ = _setup(tmp_path, monkeypatch)

    with Session() as db:
        tid = transfer.prepare(db, "admin", "127.0.0.1")["id"]
        transfer.verify(db, tid, "admin", "127.0.0.1", codes[1])
        (sftp_dir / f"{tid}.json.gz").unlink()

        with pytest.raises(HTTPException) as exc:
            transfer.verify(db, tid, "admin", "127.0.0.1", codes[2])
        assert exc.value.status_code == 500
        assert exc.value.detail["code"] == "DOWNLOAD_ERROR"
        assert str(sftp_dir) not in exc.value.detail["message"]     # ic dosya yolu sizmaz
        assert db.get(Transfer, tid).status == "FAILED"
