# Faz 18 — Sızma simülasyonları + README + demo

**Takvim:** 3. Hafta – Perşembe

## Hedef
Sızma simülasyonları + README + demo.

## Dosyalar
`backend/tests/test_security.py, README.md`

## Adımlar
1. `pytest -q` ile tüm saldırı senaryolarını çalıştır.
2. Hatalı OTP, kilit, bozuk hash, dengesiz fiş, rollback, audit zinciri.
3. README ve demo senaryosunu güncelle.

## Kabul kriteri
- Hatalı OTP, bozuk hash, dengesiz fiş, rollback testleri geçer

## Test
`pytest -q`

## Antigravity promptu
```
@test_security.py yeni saldırı senaryosu ekle.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
