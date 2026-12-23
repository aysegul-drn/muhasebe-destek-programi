# Faz 14 — OTP modalları + sayaç + telefon önizleme

**Takvim:** 3. Hafta – Çarşamba

## Hedef
OTP modalları + sayaç + telefon önizleme.

## Dosyalar
`components/OtpModal.jsx, PhoneFeed.jsx`

## Adımlar
1. OTP modalı: 6 hane, geri sayım çubuğu, kalan hak, son 20 sn kırmızı.
2. Telefon önizleme bildirim akışı (2 sn polling).
3. Kilit/süre doldu durumlarında net mesaj.

## Kabul kriteri
- Geri sayım, kalan deneme, canlı bildirim

## Test
`manuel: akışı çalıştır`

## Antigravity promptu
```
@OtpModal.jsx 6 kutulu OTP girişi + yapıştırma desteği.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
