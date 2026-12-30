# Faz 16 — Responsive + Capacitor Android projesi

**Takvim:** 3. Hafta – Perşembe

## Hedef
Responsive + Capacitor Android projesi.

## Dosyalar
`frontend/capacitor.config.json, build-apk.sh/bat`

## Adımlar
1. Mobil düzen: alt sekme, safe-area, dokunma hedefleri.
2. `capacitor.config.json` kontrolü; `build-apk` betiğiyle android projesi.
3. Yayın için `cleartext` yerine HTTPS planla.

## Kabul kriteri
- Mobil düzen bozulmaz, android/ klasörü oluşur

## Test
`bash build-apk.sh <PC_IP>`

## Antigravity promptu
```
@capacitor.config.json cleartext/https ayarını yayın için sertleştir.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
