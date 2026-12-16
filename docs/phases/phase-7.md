# Faz 7 — OTP-1 üretim + 120 sn + doğrulama

**Takvim:** 2. Hafta – Çarşamba

## Hedef
OTP-1 üretim + 120 sn + doğrulama.

## Dosyalar
`backend/app/services/otp.py, transfer.py`

## Adımlar
1. `secrets.randbelow` ile 6 haneli kod; yalnızca HMAC özeti saklanır.
2. 120 sn geçerlilik, tek kullanımlık; sabit zamanlı karşılaştırma.
3. Süre aşımında aktarım EXPIRED + dosya imha.

## Kabul kriteri
- 6 hane, HMAC özet saklanır, 120 sn sonra geçersiz

## Test
`pytest -k faz7`

## Antigravity promptu
```
@otp.py süre aşımı testini zaman atlatarak yaz.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
