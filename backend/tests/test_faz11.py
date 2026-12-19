"""FAZ 11 doğrulama testleri: GZIP aç -> kurumsal 4 sayfalı Excel (başlık stili, zebra satır, para/tarih formatı, filtre, atomik .tmp)."""
import openpyxl
import pytest
from app.services import excel_engine, packer


def _sample_payload():
    return {
        "v": 1,
        "cariler": [
            {"id": 1, "kod": "C001", "unvan": "Alfa A.Ş.", "vergi_no": "1234567890"},
            {"id": 2, "kod": "C002", "unvan": "Beta Ltd.", "vergi_no": "9876543210"},
        ],
        "faturalar": [
            {
                "id": 1, "fatura_no": "FAT-2026-001", "cari_kod": "C001", "tarih": "2026-03-15",
                "ara_toplam": "1000.50", "kdv": "200.10", "toplam": "1200.60",
            },
        ],
        "fisler": [
            {
                "id": 1, "fis_no": "FIS-2026-001", "tarih": "2026-03-15", "aciklama": "Satış kaydı",
                "satirlar": [
                    {"hesap_kodu": "120.01", "aciklama": "Alıcılar", "borc": "1200.60", "alacak": "0.00"},
                    {"hesap_kodu": "600.01", "aciklama": "Satışlar", "borc": "0.00", "alacak": "1000.50"},
                    {"hesap_kodu": "391.01", "aciklama": "KDV", "borc": "0.00", "alacak": "200.10"},
                ],
            },
        ],
    }


def test_faz11_gzip_unpack_to_corporate_excel(tmp_path):
    gz, sha = packer.pack(_sample_payload())
    unpacked = packer.unpack(gz, sha)

    meta = {"id": "tr-faz11", "count": 4, "sha256": sha, "at": "2026-03-15T10:00:00"}
    out = excel_engine.write(unpacked, meta, tmp_path, "rapor_faz11.xlsx")

    assert out.exists()
    assert not (tmp_path / ".rapor_faz11.xlsx.tmp").exists()

    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["Özet", "Cariler", "Faturalar", "Yevmiye"]

    for name in wb.sheetnames:
        ws = wb[name]
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref == ws.dimensions
        hdr = ws["A1"]
        assert hdr.font.bold is True
        assert hdr.font.color.rgb.endswith("FFFFFF")
        assert hdr.fill.fgColor.rgb.endswith("1F3A5F")
        assert ws.row_dimensions[1].height == 24

    # Özet sayfası kurum + metadata içerir
    ozet_map = {ws_row[0].value: ws_row[1].value for ws_row in wb["Özet"].iter_rows(min_row=2)}
    assert ozet_map["Kurum"] == "Muhasebe Veri Aktarım"
    assert ozet_map["SHA-256"] == sha

    # Faturalar: tarih DD.MM.YYYY, para sütunları #,##0.00
    ws_fat = wb["Faturalar"]
    assert ws_fat["C2"].number_format == "DD.MM.YYYY"
    for col in ("D", "E", "F"):
        assert ws_fat[f"{col}2"].number_format == "#,##0.00"

    # Yevmiye: 3 satır, zebra satır dolgusu (3. satır) ve borç/alacak formatı
    ws_yev = wb["Yevmiye"]
    assert ws_yev.max_row == 4
    assert ws_yev["B2"].number_format == "DD.MM.YYYY"
    assert ws_yev["E2"].number_format == "#,##0.00"
    assert ws_yev["F2"].number_format == "#,##0.00"
    assert ws_yev["A3"].fill.fgColor.rgb.endswith("F4F7FB")
    wb.close()


def test_faz11_atomic_tmp_cleanup_on_write_failure(tmp_path):
    excel_engine.SIM["fail_once"] = True
    meta = {"id": "tr-fail", "count": 1, "sha256": "a" * 64, "at": "2026-03-15T10:00:00"}
    with pytest.raises(RuntimeError):
        excel_engine.write(_sample_payload(), meta, tmp_path, "bozuk.xlsx")
    assert not (tmp_path / "bozuk.xlsx").exists()
    assert not (tmp_path / ".bozuk.xlsx.tmp").exists()
