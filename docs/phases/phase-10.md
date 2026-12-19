# Faz 10 — SFTP indirme + hash doğrulama

**Takvim:** 2. Hafta – Perşembe

## Hedef
SFTP indirme + hash doğrulama.

## Dosyalar
`transfer.py (_execute), packer.unpack`

## Adımlar
1. `_execute`: dosyayı indir, hash'i DB'deki imzayla karşılaştır.
2. Uyuşmazlık → `HASH_MISMATCH`, aktarım FAILED, dosya imha, güvenlik bildirimi.
3. Dev ucu `tamper` ile bozuk paket testi.

## Kabul kriteri
- Bozuk paket → HASH_MISMATCH, aktarım iptal

## Test
`pytest -k faz10`

## Antigravity promptu
```
@packer.py bozuk byte ile test et.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
