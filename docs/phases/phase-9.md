# Faz 9 — Brute-force kilidi + bildirim

**Takvim:** 2. Hafta – Çarşamba

## Hedef
Brute-force kilidi + bildirim.

## Dosyalar
`transfer.py, services/notifier.py`

## Adımlar
1. Hatalı denemeler aktarım bazında sayılır; 3'te LOCKED + 15 dk kilit.
2. Kilitte uzak dosya imha edilir, kullanıcı yeni aktarım başlatamaz (423).
3. Bildirim: console (önizleme) veya Telegram Bot.

## Kabul kriteri
- 3 hatalı → 15 dk kilit + dosya imha + bildirim

## Test
`pytest -k faz9`

## Antigravity promptu
```
@notifier.py Telegram bot ayarlarını .env'e ekleyip dene.
```

## Kontrol listesi
- [x] Kabul kriteri sağlandı
- [x] Test geçti
- [x] Güvenlik kuralları ihlal edilmedi
- [ ] Fazlar panosunda işaretlendi
