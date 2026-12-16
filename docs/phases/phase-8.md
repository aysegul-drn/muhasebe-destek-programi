# Faz 8 — OTP-2 zinciri

**Takvim:** 2. Hafta – Çarşamba

## Hedef
OTP-2 zinciri.

## Dosyalar
`transfer.py (verify)`

## Adımlar
1. OTP-1 doğrulanınca OTP-2 üretilir ve gönderilir.
2. Durum makinesi: OTP1_PENDING → OTP2_PENDING → COMPLETED.
3. İki kod da onaylanmadan Excel yazımı başlamaz.

## Kabul kriteri
- OTP-1 olmadan OTP-2 gelmez; ikisi de tamamlanmadan aktarım başlamaz

## Test
`pytest -k faz8`

## Antigravity promptu
```
@transfer.py durum makinesini diyagramla.
```

## Durum makinesi (`transfer.py`)
```mermaid
stateDiagram-v2
    [*] --> REJECTED : şema / mizan hatası (422)
    [*] --> OTP1_PENDING : prepare() + OTP-1
    OTP1_PENDING --> OTP2_PENDING : OTP-1 OK → OTP-2 üret
    OTP1_PENDING --> EXPIRED : OTP-1 / dosya TTL doldu (410)
    OTP1_PENDING --> LOCKED : 3 hatalı deneme + dosya imha (423)
    OTP2_PENDING --> COMPLETED : OTP-2 OK + hash OK + Excel + Auto-Purge
    OTP2_PENDING --> FAILED : HASH_MISMATCH / ROLLBACK + dosya imha
    OTP2_PENDING --> EXPIRED : OTP-2 / dosya TTL doldu (410)
    OTP2_PENDING --> LOCKED : 3 hatalı deneme + dosya imha (423)
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
