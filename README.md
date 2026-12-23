# Duaların Fazileti LIVE AI

Android/Termux için yerel kontrol paneli ve salt-okunur TikTok LIVE olay köprüsü.

## Hızlı başlangıç

```sh
pkg update -y && pkg upgrade -y
pkg install -y git python
git clone -b feature/turnkey-live-ai https://github.com/erhande27/dualarin-fazileti-live-ai.git
cd dualarin-fazileti-live-ai/backend
bash setup-termux.sh
bash start-termux.sh
```

Sonra telefondaki tarayıcıdan **http://127.0.0.1:8000/** adresini açın. Detaylı kurulum, güvenlik, Android pil ayarları ve test adımları için [backend/README.md](backend/README.md) dosyasına bakın.

## Güvenlik ve kapsam

- TikTok parolası, oturum çerezi veya doğrulama kodu istenmez.
- Köprü salt-okunurdur; otomatik yorum göndermez ve moderasyon yapmaz.
- API anahtarı `backend/.env` içinde tutulur; Git'e eklenmez.
- TikTokLive resmi olmayan bir kütüphanedir; bağlantı sürekliliği garanti edilemez.
- Gerçek takip/hediye ve Android arka plan testleri gerçek yayın üzerinde tamamlanmadan sistem üretim için tam doğrulanmış sayılmaz.
