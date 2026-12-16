"""FAZ 6 doğrulama testleri: Mizan (Borç == Alacak, Decimal) ve Pydantic şema kuralları."""
import pytest
from app.services import validator


def _valid_payload():
    return {
        "v": 1,
        "cariler": [{"id": 1, "kod": "C001", "unvan": "Alfa A.S.", "vergi_no": "1234567890"}],
        "faturalar": [{
            "id": 1, "fatura_no": "FAT-001", "cari_kod": "C001", "tarih": "2026-01-10",
            "ara_toplam": "100.10", "kdv": "20.02", "toplam": "120.12",
        }],
        "fisler": [{
            "id": 1, "fis_no": "FIS-001", "tarih": "2026-01-10", "aciklama": "Satis",
            "satirlar": [
                {"hesap_kodu": "120.01", "aciklama": "Alicilar", "borc": "120.12", "alacak": "0.00"},
                {"hesap_kodu": "600.01", "aciklama": "Satislar", "borc": "0.00", "alacak": "100.10"},
                {"hesap_kodu": "391.01", "aciklama": "KDV", "borc": "0.00", "alacak": "20.02"},
            ],
        }],
    }


def test_faz6_valid_payload_passes_decimal_mizan():
    res = validator.validate_payload(_valid_payload())
    assert len(res.fisler) == 1


def test_faz6_unbalanced_mizan_raises_validation_failed():
    p = _valid_payload()
    p["fisler"][0]["satirlar"][0]["borc"] = "120.13"  # 0.01 fark (Decimal hassasiyeti)
    with pytest.raises(validator.ValidationFailed) as exc:
        validator.validate_payload(p)
    assert exc.value.kind == "MIZAN_DENGESIZ"


def test_faz6_schema_rules_fatura_and_satir_one_side():
    # 1) Fatura ara_toplam + kdv != toplam
    p1 = _valid_payload()
    p1["faturalar"][0]["toplam"] = "999.00"
    with pytest.raises(validator.ValidationFailed) as e1:
        validator.validate_payload(p1)
    assert e1.value.kind == "SEMA_HATASI"

    # 2) Satirda borc ve alacak ayni anda > 0 olamaz (yeni sema kurali)
    p2 = _valid_payload()
    p2["fisler"][0]["satirlar"][0] = {"hesap_kodu": "120.01", "aciklama": "Hata", "borc": "120.12", "alacak": "10.00"}
    with pytest.raises(validator.ValidationFailed) as e2:
        validator.validate_payload(p2)
    assert e2.value.kind == "SEMA_HATASI"

    # 3) Satirda borc ve alacak ikisi birden 0 olamaz (yeni sema kurali)
    p3 = _valid_payload()
    p3["fisler"][0]["satirlar"].append({"hesap_kodu": "100", "aciklama": "Bos", "borc": "0.00", "alacak": "0.00"})
    with pytest.raises(validator.ValidationFailed) as e3:
        validator.validate_payload(p3)
    assert e3.value.kind == "SEMA_HATASI"

    # 4) Gecersiz hesap kodu deseni ve tek satirli fis reddedilir
    p4 = _valid_payload()
    p4["fisler"][0]["satirlar"] = [{"hesap_kodu": "ABC", "aciklama": "", "borc": "10.00", "alacak": "0.00"}]
    with pytest.raises(validator.ValidationFailed) as e4:
        validator.validate_payload(p4)
    assert e4.value.kind == "SEMA_HATASI"
