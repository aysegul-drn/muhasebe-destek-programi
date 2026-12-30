"""FAZ 1-12 + 18: uçtan uca ve saldırı simülasyonları. Çalıştır: pytest -q"""
from conftest import last_otp

def start(c): return c.post("/api/transfers")
def ok_flow(c):
    t = start(c).json(); tid = t["id"]
    assert c.post(f"/api/transfers/{tid}/verify", json={"code": last_otp(c)}).json()["status"] == "OTP2_PENDING"
    return tid

def test_faz1_6_happy_path_and_delta(client):
    assert client.get("/api/stats").json()["total"] > 0
    tid = ok_flow(client)
    r = client.post(f"/api/transfers/{tid}/verify", json={"code": last_otp(client)}).json()
    assert r["status"] == "COMPLETED"
    assert client.get(f"/api/transfers/{tid}/excel").status_code == 200
    assert client.get("/api/stats").json()["total"] == 0          # delta: tekrar gelmez
    assert start(client).json()["status"] == "NO_DATA"

def test_faz6_unbalanced_blocked(client):
    client.post("/api/dev/new-data"); client.post("/api/dev/unbalanced")
    r = start(client)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "MIZAN_DENGESIZ"

def test_faz10_tampered_hash(client):
    from app.database import SessionLocal; from app.models import YevmiyeFisi
    with SessionLocal() as db:
        for f in db.query(YevmiyeFisi).filter(YevmiyeFisi.fis_no.like("%-X")).all(): db.delete(f)
        db.commit()
    if client.get("/api/stats").json()["total"] == 0: client.post("/api/dev/new-data")
    tid = ok_flow(client)
    client.post(f"/api/dev/tamper?tid={tid}")
    r = client.post(f"/api/transfers/{tid}/verify", json={"code": last_otp(client)})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "HASH_MISMATCH"

def test_faz12_rollback(client):
    client.post("/api/dev/fail-excel")
    tid = ok_flow(client)
    r = client.post(f"/api/transfers/{tid}/verify", json={"code": last_otp(client)})
    assert r.json()["detail"]["code"] == "ROLLBACK"
    assert client.get("/api/stats").json()["total"] > 0           # kayıtlar geri alındı

def test_faz18_unauth_and_path_traversal(client):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as anon:
        for path in ("/api/stats", "/api/audit", "/api/transfers"):
            assert anon.get(path).status_code == 401
        assert anon.post("/api/transfers").status_code == 401
    # path traversal denemesi dosya veya Excel sızdırmamalı
    r = client.get("/api/transfers/..%2F..%2Fetc%2Fpasswd/excel")
    assert "root:" not in r.text and "spreadsheet" not in r.headers.get("content-type", "")
    assert r.status_code in (400, 404, 422) or "text/html" in r.headers.get("content-type", "")

def test_faz18_invalid_otp_format_and_replay(client):
    if client.get("/api/stats").json()["total"] == 0: client.post("/api/dev/new-data")
    t = start(client).json(); tid = t["id"]
    # SQLi / geçersiz biçim denemesi reddedilmeli
    for bad in ("abc", "123", "' OR 1=1--"):
        r = client.post(f"/api/transfers/{tid}/verify", json={"code": bad})
        assert r.status_code in (400, 422)
    # OTP-1 doğru girilir, aynı kod OTP-2 olarak tekrar kullanılamaz (replay koruması)
    otp1 = last_otp(client)
    assert client.post(f"/api/transfers/{tid}/verify", json={"code": otp1}).json()["status"] == "OTP2_PENDING"
    replay = client.post(f"/api/transfers/{tid}/verify", json={"code": otp1})
    assert replay.status_code in (400, 401, 409, 422)
    # Kalan denemelerle doğru OTP-2 girilerek kayıt temizlenir
    assert client.post(f"/api/transfers/{tid}/verify", json={"code": last_otp(client)}).json()["status"] == "COMPLETED"

def test_faz9_bruteforce_lock(client):
    if client.get("/api/stats").json()["total"] == 0: client.post("/api/dev/new-data")
    t = start(client).json(); tid = t["id"]
    for i in range(3):
        r = client.post(f"/api/transfers/{tid}/verify", json={"code": "000000"})
    assert r.status_code == 423
    assert start(client).status_code == 423                        # oturum kilitli

def test_faz12_audit_chain(client):
    a = client.get("/api/audit").json()
    assert a["chain"]["ok"] and a["chain"]["checked"] > 5
    from app.database import engine
    from sqlalchemy import text
    import pytest
    with pytest.raises(Exception):
        with engine.begin() as c: c.execute(text("UPDATE audit_log SET user='x'"))
