# Faz 5 — 10 dk TTL + Auto-Purge

**Takvim:** 1. Hafta – Perşembe

## Hedef
10 dk TTL + Auto-Purge.

## Dosyalar
`sftp.py (purge_expired), main.py (arka plan döngüsü), transfer.py`

## Adımlar
1. `purge_expired(ttl)` mtime'a göre eski dosyaları siler.
2. `main.py` arka plan döngüsü 30 sn'de bir çalışır; bekleyen aktarımlar EXPIRED olur.
3. Aktarım sonunda dosya `_purge` ile anında silinir.

## Kabul kriteri
- TTL dolan dosya silinir, aktarım sonrası dosya kalmaz

## Test
`pytest -k faz5`

## Antigravity promptu
```
@sftp.py TTL'i 1 dk yapıp purge döngüsünü doğrula.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
