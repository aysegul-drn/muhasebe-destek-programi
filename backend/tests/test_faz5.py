"""FAZ 5 doğrulama testleri: 10 dk/1 dk TTL, purge_expired, expire_stale, _sweep ve aktarım sonrası Auto-Purge."""
import os
import stat
import time
import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
import paramiko
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import config as C, main, transfer
from app.database import Base
from app.models import AuditLog, Cari, Fatura, Transfer, YevmiyeFisi, YevmiyeSatir, now
from app.services import otp
from app.services.sftp import Remote, remote


def _mem_session():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)


def test_faz5_purge_expired_1min_ttl_local(tmp_path, monkeypatch):
    sftp_dir = tmp_path / "sftp_sim"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    r = Remote()

    old_name = f"{uuid.uuid4()}.json.gz"
    fresh_name = f"{uuid.uuid4()}.json.gz"
    r.upload(old_name, b"old")
    r.upload(fresh_name, b"fresh")
    (sftp_dir / "alt_dizin").mkdir()

    # old_name'i 90 sn geriye al, TTL = 1 dk (60 sn)
    t_old = time.time() - 90
    os.utime(sftp_dir / old_name, (t_old, t_old))

    gone = r.purge_expired(ttl_minutes=1)
    assert gone == [old_name]
    assert not (sftp_dir / old_name).exists()
    assert (sftp_dir / fresh_name).exists()
    assert (sftp_dir / "alt_dizin").is_dir()


def test_faz5_purge_expired_sftp_mode(monkeypatch):
    removed = []
    now_ts = time.time()
    old_file = f"{uuid.uuid4()}.json.gz"
    fresh_file = f"{uuid.uuid4()}.json.gz"
    attrs = [
        SimpleNamespace(filename=old_file, st_mtime=now_ts - 120, st_mode=stat.S_IFREG | 0o600),
        SimpleNamespace(filename=fresh_file, st_mtime=now_ts - 10, st_mode=stat.S_IFREG | 0o600),
        SimpleNamespace(filename="subdir", st_mtime=now_ts - 999, st_mode=stat.S_IFDIR | 0o755),
    ]

    class _SFTP:
        def listdir_attr(self, path): return attrs
        def remove(self, path): removed.append(path)
        def close(self): pass

    class _SSH:
        def load_system_host_keys(self): pass
        def set_missing_host_key_policy(self, p): pass
        def connect(self, *a, **kw): pass
        def open_sftp(self): return _SFTP()
        def close(self): pass

    monkeypatch.setattr(paramiko, "SSHClient", _SSH)
    monkeypatch.setattr(C, "SFTP_MODE", "sftp")
    monkeypatch.setattr(C, "SFTP_REMOTE_DIR", "/upload/muhasebe/")
    monkeypatch.setattr(C, "SFTP_HOST_KEY_POLICY", "reject")

    gone = Remote().purge_expired(ttl_minutes=1)
    assert gone == [old_file]
    assert removed == [f"/upload/muhasebe/{old_file}"]


def test_faz5_expire_stale_and_sweep(tmp_path, monkeypatch):
    sftp_dir = tmp_path / "sftp_sim"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "FILE_TTL_MINUTES", 1)

    Session = _mem_session()
    monkeypatch.setattr(main, "SessionLocal", Session)

    old_id, fresh_id = str(uuid.uuid4()), str(uuid.uuid4())
    old_name, fresh_name = f"{old_id}.json.gz", f"{fresh_id}.json.gz"
    remote.upload(old_name, b"expired-data")
    remote.upload(fresh_name, b"active-data")
    t_old = time.time() - 90
    os.utime(sftp_dir / old_name, (t_old, t_old))

    with Session() as db:
        db.add_all([
            Transfer(id=old_id, user="admin", ip="127.0.0.1", status="OTP1_PENDING",
                     remote_name=old_name, expires_at=now() - timedelta(minutes=2)),
            Transfer(id=fresh_id, user="admin", ip="127.0.0.1", status="OTP2_PENDING",
                     remote_name=fresh_name, expires_at=now() + timedelta(minutes=5)),
        ])
        db.commit()

    # Arka plan _sweep() hem purge_expired(1) hem expire_stale() calistirir
    main._sweep()

    assert not (sftp_dir / old_name).exists()
    assert (sftp_dir / fresh_name).exists()
    with Session() as db:
        t_old_row = db.get(Transfer, old_id)
        t_fresh_row = db.get(Transfer, fresh_id)
        assert t_old_row.status == "EXPIRED"
        assert t_fresh_row.status == "OTP2_PENDING"
        audits = db.scalars(select(AuditLog).where(AuditLog.transfer_id == old_id, AuditLog.action == "EXPIRED")).all()
        assert len(audits) == 1


def test_faz5_auto_purge_after_completed_transfer(tmp_path, monkeypatch):
    sftp_dir, exp_dir = tmp_path / "sftp_sim", tmp_path / "exports"
    monkeypatch.setattr(C, "SFTP_MODE", "local")
    monkeypatch.setattr(C, "LOCAL_REMOTE_DIR", sftp_dir)
    monkeypatch.setattr(C, "EXPORT_DIR", exp_dir)
    monkeypatch.setattr(C, "NOTIFY_MODE", "console")

    Session = _mem_session()
    sent_codes = []
    orig_issue = otp.issue

    def _capture_issue(db, tid, stage):
        code = orig_issue(db, tid, stage)
        sent_codes.append(code)
        return code

    monkeypatch.setattr(otp, "issue", _capture_issue)

    with Session() as db:
        c = Cari(kod="C001", unvan="Test A.S.", vergi_no="1234567890")
        db.add(c); db.flush()
        db.add(Fatura(fatura_no="FAT-1", cari_id=c.id, tarih=date(2026, 1, 1),
                      ara_toplam=Decimal("100.00"), kdv=Decimal("20.00"), toplam=Decimal("120.00")))
        db.add(YevmiyeFisi(fis_no="FIS-1", tarih=date(2026, 1, 1), aciklama="Satis", satirlar=[
            YevmiyeSatir(hesap_kodu="120", borc=Decimal("120.00"), alacak=Decimal("0.00")),
            YevmiyeSatir(hesap_kodu="600", borc=Decimal("0.00"), alacak=Decimal("120.00")),
        ]))
        db.commit()

        prep = transfer.prepare(db, "admin", "127.0.0.1")
        tid = prep["id"]
        remote_file = sftp_dir / f"{tid}.json.gz"
        assert remote_file.exists()

        v1 = transfer.verify(db, tid, "admin", "127.0.0.1", sent_codes[0])
        assert v1["status"] == "OTP2_PENDING"
        assert remote_file.exists()

        v2 = transfer.verify(db, tid, "admin", "127.0.0.1", sent_codes[1])
        assert v2["status"] == "COMPLETED"
        assert not remote_file.exists()
        assert list(sftp_dir.iterdir()) == []
