# Muhasebe Veri Aktarım ve Onay Otomasyonu

Delta Sync → minified JSON + GZIP + SHA-256 → SFTP (10 dk TTL) → çift aşamalı OTP → mizan/hash kontrolü → kurumsal Excel → Auto-Purge, Rollback, değiştirilemez Audit Log, canlı bildirim.

## Çalıştır (tek komut)
Gereken: **Python 3.10+** ve **Node.js 18+**.
- Windows: `start.bat` çift tıkla • Mac/Linux: `bash start.sh`
- Açılır: **http://localhost:8000** — giriş `admin` / `Admin!2026` (`backend/.env` içinden değiştir)

İlk çalıştırma bağımlılıkları kurar, `.env` üretir (rastgele SECRET_KEY), arayüzü derler, demo veriyi ekler. Sonraki çalıştırmalar saniyeler sürer.

## Demo akışı
1. **İçe aktar** → sağdaki telefon önizlemede **OTP-1** belirir → gir → **OTP-2** belirir → gir → Excel iner.
2. 🧪 *Güvenlik simülasyonları* (dev): dengesiz fiş, bozuk hash, Excel hatası (rollback), 3 hatalı OTP (15 dk kilit).
3. **Denetim** sekmesi hash zincirini doğrular, **Fazlar** sekmesi 18 fazlık To-Do panosudur.

## Gerçek servisler (isteğe bağlı, `backend/.env`)
- SFTP: `SFTP_MODE=sftp` + `SFTP_HOST/USER/PASSWORD` (host anahtarı `known_hosts`'ta olmalı) 
- Telegram bildirimi + OTP: `NOTIFY_MODE=telegram`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (kod DB'ye yazılmaz)
- MySQL: `DATABASE_URL=mysql+pymysql://...`
- FCM: `services/notifier.py` içindeki `send()`'e eklenir (Firebase `google-services.json` gerekir).

## Android APK
Bir kerelik önkoşul: Android Studio + JDK 17 + `ANDROID_HOME`.
`bash build-apk.sh 192.168.1.20` (veya `build-apk.bat`; varsayılan `https`, yerel test için ikinci parametre `http`) → `frontend/android/app/build/outputs/apk/debug/app-debug.apk`
IP = bilgisayarın yerel ağ IP'si (emülatör: `10.0.2.2`); telefon ve PC aynı ağda olmalı. Yayın derlemesinde `capacitor.config.json` `cleartext: false` ve `https` ile sertleştirilmiştir.

## Test
`cd backend && pytest -q` (yetkisiz erişim, path traversal, OTP replay/biçim/hata, 15 dk kilit, bozuk hash, dengesiz fiş, rollback, audit zinciri)

## Antigravity ile çalışma
Klasörü workspace olarak aç. `AGENTS.md` + `.agent/rules/*` otomatik okunur. Her gün: yeni sohbet → `@AGENTS.md @ROADMAP.md` + `docs/FAZLAR.md`'deki günün 3 promptu. `/faz-ilerle` ve `/guvenlik-testi` workflow'ları hazır.

## Yapı
```
backend/app/  config, database, models(Faz1) • services/{delta_sync(2), packer(3), sftp(4-5), validator(6), otp(7-8), notifier(9), excel_engine(11), audit(12)} • transfer.py (akış, 10/12) • api.py • main.py
backend/tests/test_security.py (Faz 18)     frontend/src/{App.jsx, components/*}
```
Not: Mizan/hash/rollback/purge kuralları sunucuda zorunludur; arayüz atlatılamaz.
