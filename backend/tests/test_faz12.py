"""FAZ 12 doğrulama testleri: Excel hatasında SQL rollback, ORM+DB trigger AuditLog değiştirilemezliği, zincir bozulma tespiti ve /api/audit/verify."""
from datetime import date
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from app import config as C, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, Transfer, YevmiyeFisi, YevmiyeSatir
from app.services import audit, excel_engine, otp


def _mem_engine_and_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    with eng.begin() as c:
        c.execute(text("CREATE TRIGGER audit_no_upd BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit immutable'); END"))
        c.execute(text("CREATE TRIGGER audit_no_del BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit immutable'); END"))
    return eng, sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)


def test_faz12_rollback_restores_sql_and_keeps_audit_chain(tmp_path, monkeypatch):
    sftp_dir, exp_dir = tmp_path / "sftp_sim", tmp_path / "exports"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "EXPORT_DIR", exp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")

    _, Session = _mem_engine_and_session()
    codes = {}
    orig_issue = otp.issue

    def _cap(db, tid, stage):
        c = orig_issue(db, tid, stage)
        codes[stage] = c
        return c

    monkeypatch.setattr(otp, "issue", _cap)

    with Session() as db:
        c = Cari(kod="C12", unvan="Rollback A.S.", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="FAT-12", cari_id=c.id, tarih=date(2026, 3, 1),
                      ara_toplam=Decimal("50.00"), kdv=Decimal("10.00"), toplam=Decimal("60.00")))
        db.add(YevmiyeFisi(fis_no="FIS-12", tarih=date(2026, 3, 1), satirlar=[
            YevmiyeSatir(hesap_kodu="100", borc=Decimal("60.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("60.00")),
        ]))
        db.commit()

        tid = transfer.prepare(db, "admin", "127.0.0.1")["id"]
        transfer.verify(db, tid, "admin", "127.0.0.1", codes[1])

        excel_engine.SIM["fail_once"] = True
        with pytest.raises(HTTPException) as exc:
            transfer.verify(db, tid, "admin", "127.0.0.1", codes[2])
        assert exc.value.status_code == 500
        assert exc.value.detail["code"] == "ROLLBACK"
        # Ic hata ayrintisi / dosya yolu sizmaz
        assert str(exp_dir) not in exc.value.detail["message"]

        # SQL kayitlari geri alindi (is_transferred == 0) ve uzak dosya imha edildi
        assert db.scalar(select(Cari.is_transferred)) == 0
        assert db.scalar(select(Fatura.is_transferred)) == 0
        assert db.scalar(select(YevmiyeFisi.is_transferred)) == 0
        assert db.get(Transfer, tid).status == "FAILED"
        assert not (sftp_dir / f"{tid}.json.gz").exists()
        assert audit.verify_chain(db)["ok"] is True


def test_faz12_audit_immutable_orm_trigger_and_tamper_detection():
    eng, Session = _mem_engine_and_session()
    with Session() as db:
        a1 = audit.log(db, "admin", "127.0.0.1", "LOGIN", "", "giris")
        a2 = audit.log(db, "admin", "127.0.0.1", "PREPARED", "t1", "hazirlandi")
        db.commit()

        rep = audit.chain_report(db)
        assert rep["ok"] is True and rep["checked"] == 2
        assert rep["first_id"] == a1.id and rep["last_id"] == a2.id
        assert rep["head_hash"] == a2.hash

        # 1) ORM UPDATE ve DELETE engelli
        a1.detail = "degistirildi"
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()

        row = db.get(AuditLog, a1.id)
        db.delete(row)
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()

    # 2) DB trigger raw SQL UPDATE ve DELETE engeller
    with pytest.raises(Exception):
        with eng.begin() as conn:
            conn.execute(text("UPDATE audit_log SET detail='hacked' WHERE id=1"))
    with pytest.raises(Exception):
        with eng.begin() as conn:
            conn.execute(text("DELETE FROM audit_log WHERE id=1"))

    # 3) Trigger disi mudehale simule edilirse verify_chain bozulmayi yakalar
    with eng.begin() as conn:
        conn.execute(text("DROP TRIGGER audit_no_upd"))
        conn.execute(text("UPDATE audit_log SET detail='tampered' WHERE id=1"))
    with Session() as db:
        bad = audit.verify_chain(db)
        assert bad["ok"] is False and bad["broken_at"] == 1


def test_faz12_audit_verify_endpoint(client):
    r = client.get("/api/audit/verify")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["checked"] >= 1
    assert len(body["head_hash"]) == 64 and "verified_at" in body

    # Yetkisiz erisim 401 doner
    unauth = client.get("/api/audit/verify", headers={"Authorization": ""})
    assert unauth.status_code == 401
