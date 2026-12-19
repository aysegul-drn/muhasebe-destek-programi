# Faz 12 — Rollback + değiştirilemez Audit Log

**Takvim:** 2. Hafta – Perşembe

## Hedef
Rollback + değiştirilemez Audit Log.

## Dosyalar
`transfer.py (_fail), services/audit.py, models.py`

## Adımlar
1. Kayıtları işaretle → Excel yaz → hata olursa `db.rollback()`.
2. Audit log: hash zinciri, ORM + DB trigger ile UPDATE/DELETE engeli.
3. `/api/audit` zincir doğrulamasını döndürsün.

## Kabul kriteri
- Excel hatasında SQL geri alınır; audit UPDATE/DELETE engelli, zincir doğrulanır

## Test
`pytest -k faz12`

## Antigravity promptu
```
@audit.py zincir doğrulamasına rapor endpoint'i ekle.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
