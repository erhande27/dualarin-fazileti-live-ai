# Duaların Fazileti LIVE AI — Yerel kurulum

Bu sürüm, Android/Termux üzerinde çalışan tek yönetim paneli, salt-okunur TikTok LIVE köprüsü ve SQLite tabanlı kalıcı kayıt katmanıdır.

## Tek seferlik Termux kurulumu

Termux'u F-Droid veya resmi GitHub sürümünden kurun (Play Store'daki eski sürümü kullanmayın). Projeyi şu şekilde alın:

```sh
pkg update -y && pkg upgrade -y
pkg install -y git python
git clone https://github.com/erhande27/dualarin-fazileti-live-ai.git
cd dualarin-fazileti-live-ai/backend
bash setup-termux.sh
```

Kurulum betiği Python bağımlılıklarını kurar ve yalnızca yoksa güçlü, rastgele bir `.env` anahtarı oluşturur. Anahtar ekrana yazdırılmaz ve Git'e eklenmez.

## Her yayın öncesi başlatma

Termux'ta:

```sh
cd ~/dualarin-fazileti-live-ai/backend
bash start-termux.sh
```

Aynı telefonda Chrome'u açıp `http://127.0.0.1:8000/` adresine gidin. Panelde:
1. TikTok kullanıcı adını yazın (başında @ olabilir).
2. Yerel API anahtarını girin. Anahtarı görmek için Termux'ta `cat .env` kullanmanız gerekir; bu değeri kimseyle paylaşmayın ve sohbetlere göndermeyin.
3. **Gerçek LIVE bağlantısı** düğmesine basın.
4. Durumun **connected** olmasını bekleyin.

Sağlık kontrolü: `http://127.0.0.1:8000/health`. API anahtarı gerektirmeyen tek endpoint budur.

## Uzak erişim — Cloudflare Quick Tunnel (geçici)

İkinci bir Termux oturumunda, yerel API sunucusu çalışır durumda kalsın ve şu komutu çalıştırın:

```sh
pkg install -y cloudflared
cloudflared tunnel --protocol http2 --url http://127.0.0.1:8000
```

Komutun verdiği `https://....trycloudflare.com` adresini başka cihazdaki tarayıcıda açın. Tunnel oturumu açık kaldığı sürece adres çalışır; oturum kapanırsa veya tünel yeniden oluşturulursa adres değişebilir. Bu, üretim için garantili bir barındırma yöntemi değildir.

Kontrol sırası:

1. Telefonda `curl -i http://127.0.0.1:8000/health` sonucu `200 OK` olmalı.
2. Başka cihazda `https://....trycloudflare.com/health` açıldığında JSON içinde `"ok": true` görünmeli.
3. Ardından kök adresi açıp API anahtarını panelde girin. Anahtarı sohbet, URL veya ekran görüntüsüyle paylaşmayın.
4. Panel açılıyor ama veri gelmiyorsa tarayıcı geliştirici konsolundaki ağ hatasını ve Tunnel oturumundaki ilgili hata satırını inceleyin.

Cloudflare Quick Tunnel adresi herkese açık bir URL'dir. Yönetim uçları API anahtarıyla korunur; yine de anahtarı yalnızca güvendiğiniz cihazlarda kullanın. Kalıcı/üretim kullanımı için Cloudflare hesabına bağlı, erişim politikasıyla korunan Named Tunnel tercih edin. Uygulama portunu doğrudan internete açmayın.

## Android'in arka plan sınırları

- Android Ayarlar → Uygulamalar → Termux → Pil bölümünde **Kısıtlanmamış / Unrestricted** seçin.
- İlk gerçek testte Termux'u kapatmayın; mümkünse ekranı açık tutun. Üreticiye göre Android arka plan süreçlerini durdurabilir.
- TikTok LIVE aynı telefonda açıkken Android TikTok'u duraklatırsa köprü de çevrimdışı görünebilir. Otomatik yeniden bağlanma bunu tekrar denemeye çalışır ama TikTok/Android tarafından durdurulan işlemi garantiyle canlı tutamaz.
- Tek telefonla kararlılık sağlanamazsa köprüyü bilgisayarda veya ikinci telefonda çalıştırın; TikTok yayını ilk telefonda kalabilir.
- Sunucu yalnızca `127.0.0.1` üzerinde dinler; portu internete açmayın.

## Dahil olan özellikler

- Gerçek LIVE yorum, takip ve hediye olaylarını alma (TikTokLive kütüphanesi desteklediği sürece).
- Bütün yorum, takip, hediye ve bağlantı olaylarını SQLite veritabanına kalıcı kaydetme; son 500 olay ayrıca hızlı canlı akış belleğinde tutulur.
- Yorumları dua isteği, soru, selamlama veya genel yorum olarak otomatik sınıflandırma.
- Dua isteklerini ayrı kuyrukta tutma; beklemede / yanıtlandı / arşivlendi durumlarını yönetme.
- Her yorum için yanıt taslağı oluşturma; düzenleme, onaylama ve kapatma. Onaylama TikTok'a mesaj göndermez.
- Kaynak bağlantılı Kur'an ve hadis içerik kütüphanesi.
- Takip ve hediye sayımları, hediye türü/miktarı dökümü ve tarih aralıklı raporlar.
- Olay geçmişini CSV olarak dışa aktarma ve yayın notlarını sunucu veritabanında saklama.
- Hediye serilerinin ara olaylarını saymama.
- Bağlantı kesilince 2 saniyeden başlayıp en fazla 30 saniyeye çıkan artan aralıklarla otomatik yeniden bağlanma denemesi.
- Yerel panelde bağlantı durumu, olay akışı ve sayaçlar.
- Sayaçlar ve raporlar sunucudaki kalıcı olay kayıtlarından hesaplanır; sayfa yenilemesi sayaçları sıfırlamaz.
- API anahtarı panel belleğinde tutulur; HTML'ye veya localStorage'a yazılmaz.

## Kalıcı veri ve yönetim API'si

- Varsayılan veritabanı: `backend/data/live_ai.sqlite3` (SQLite WAL). `LIVE_AI_DB_PATH` ile başka bir yol belirlenebilir.
- Veritabanı, olay geçmişi, dua kuyruğu, yanıt taslakları ve yayın notlarını saklar. `.gitignore` veritabanı ve WAL dosyalarının Git'e girmesini engeller.
- Panel bölümleri: Canlı akış, Dua istekleri, Yanıt taslakları, Kaynak kütüphanesi, Raporlar / CSV dışa aktarma.
- API: `/api/management/overview`, `/prayers`, `/drafts`, `/content`, `/reports`, `/notes`, `/export.csv` (tam yollar `/api/management/...`). Tüm yönetim uçları `X-API-Key` ister.
- Veritabanı dosyasını yayınlar arasında ayrıca yedekleyin. Telefon kaybolması/bozulmasına karşı SQLite tek başına yedekleme yerine geçmez.

## Sınırlar / canlı yayın öncesi kontrol

- TikTokLive resmi TikTok API'si değildir; TikTok'un Webcast protokolü değişirse bağlantı bozulabilir.
- İzleyici sayısı bu köprüde mevcut değildir.
- Bu sürüm yorumları otomatik yanıtlamaz, sohbet mesajı göndermez, TikTok moderasyonu yapmaz, hediye karşılığı işlem gerçekleştirmez. Taslak onayı yalnızca paneldeki taslak durumunu değiştirir.
- Dua isteği sınıflandırması anahtar kelime tabanlı ilk ayrımdır; yanlış pozitif/negatif olabilir ve insan kontrolü gerektirir.
- Gerçek takip ve hediye olayları mutlaka ikinci bir hesaptan test yayınıyla doğrulanmalıdır. Otomatik testler gerçek TikTok sunucusunu veya Android'in arka plan davranışını simüle etmez.
- Yayın hesabının kullanıcı adı doğru olmalı ve hesap test sırasında gerçekten LIVE olmalıdır.

## Testler

```sh
cd ~/dualarin-fazileti-live-ai/backend
python -m unittest discover -s tests -v
```
