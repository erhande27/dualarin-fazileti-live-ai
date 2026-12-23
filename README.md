# Duaların Fazileti LIVE AI

Android/Termux için tek yönetim paneli, salt-okunur TikTok LIVE olay köprüsü ve kalıcı SQLite kayıt sistemi.

Panel; canlı yorumları sınıflandırır, dua isteklerini ayrı kuyruğa alır, kaynak bağlantılı içerik sunar, yanıt taslakları üretir, takip/hediye raporları hazırlar ve olay geçmişini CSV dışa aktarır. Taslaklar otomatik olarak TikTok'a gönderilmez.

## Hızlı başlangıç

```sh
pkg update -y && pkg upgrade -y
pkg install -y git python
git clone https://github.com/erhande27/dualarin-fazileti-live-ai.git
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
