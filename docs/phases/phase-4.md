# Faz 4 — Paramiko SFTP yükleme

**Takvim:** 1. Hafta – Perşembe

## Hedef
Paramiko SFTP yükleme.

## Dosyalar
`backend/app/services/sftp.py`

## Adımlar
1. Paramiko bağlantısı: host key `RejectPolicy`, zaman aşımları.
2. Yükleme `.part` → rename ile atomik; dosya modu 600; dosya adı regex ile doğrulanır.
3. `SFTP_MODE=local` ile sunucusuz test, `sftp` ile gerçek sunucu.

## Kabul kriteri
- Atomik yükleme (.part→rename), host key reddi varsayılan

## Test
`pytest -k faz4`

## Antigravity promptu
```
@sftp.py gerçek sunucu modunu (SFTP_MODE=sftp) .env ile dene.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
