# Faz 11 — GZIP aç → kurumsal Excel

**Takvim:** 2. Hafta – Perşembe

## Hedef
GZIP aç → kurumsal Excel.

## Dosyalar
`backend/app/services/excel_engine.py`

## Adımlar
1. `excel_engine.write()`: Özet, Cariler, Faturalar, Yevmiye sayfaları.
2. Başlık stili, dondurulmuş satır, filtre, para `#,##0.00`, tarih `DD.MM.YYYY`.
3. Önce `.tmp`, başarılıysa atomik yeniden adlandırma.

## Kabul kriteri
- 4 sayfa, başlık stili, para/tarih formatı, filtre

## Test
`pytest -k faz11`

## Antigravity promptu
```
@excel_engine.py firma logosu/renk ekle.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
