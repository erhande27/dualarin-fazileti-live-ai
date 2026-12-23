# Duaların Fazileti LIVE AI — Yerel kurulum

Bu sürüm, Android/Termux üzerinde çalışan yerel bir kontrol paneli ve salt-okunur TikTok LIVE köprüsüdür.

## Tek seferlik Termux kurulumu

Termux'u F-Droid veya resmi GitHub sürümünden kurun (Play Store'daki eski sürümü kullanmayın). Projeyi şu şekilde alın:

```sh
pkg update -y && pkg upgrade -y
pkg install -y git python
git clone -b feature/turnkey-live-ai https://github.com/erhande27/dualarin-fazileti-live-ai.git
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

## Android'in arka plan sınırları

- Android Ayarlar → Uygulamalar → Termux → Pil bölümünde **Kısıtlanmamış / Unrestricted** seçin.
- İlk gerçek testte Termux'u kapatmayın; mümkünse ekranı açık tutun. Üreticiye göre Android arka plan süreçlerini durdurabilir.
- TikTok LIVE aynı telefonda açıkken Android TikTok'u duraklatırsa köprü de çevrimdışı görünebilir. Otomatik yeniden bağlanma bunu tekrar denemeye çalışır ama TikTok/Android tarafından durdurulan işlemi garantiyle canlı tutamaz.
- Tek telefonla kararlılık sağlanamazsa köprüyü bilgisayarda veya ikinci telefonda çalıştırın; TikTok yayını ilk telefonda kalabilir.
- Sunucu yalnızca `127.0.0.1` üzerinde dinler; portu internete açmayın.

## Dahil olan özellikler

- Gerçek LIVE yorum, takip ve hediye olaylarını alma (TikTokLive kütüphanesi desteklediği sürece).
- Son 500 olayı bellekte tutma; sunucu yeniden başlarsa olay geçmişi sıfırlanır.
- Hediye serilerinin ara olaylarını saymama.
- Bağlantı kesilince 2 saniyeden başlayıp en fazla 30 saniyeye çıkan artan aralıklarla otomatik yeniden bağlanma denemesi.
- Yerel panelde bağlantı durumu, olay akışı ve sayaçlar.
- Olay imleci tarayıcıda saklanır; sayfa yenilenince eski olaylar tekrar sayılmaz.
- API anahtarı panel belleğinde tutulur; HTML'ye veya localStorage'a yazılmaz.

## Sınırlar / canlı yayın öncesi kontrol

- TikTokLive resmi TikTok API'si değildir; TikTok'un Webcast protokolü değişirse bağlantı bozulabilir.
- İzleyici sayısı bu köprüde mevcut değildir.
- Bu sürüm yorumları otomatik yanıtlamaz, sohbet mesajı göndermez, moderasyon yapmaz, hediye karşılığı işlem gerçekleştirmez.
- Gerçek takip ve hediye olayları mutlaka ikinci bir hesaptan test yayınıyla doğrulanmalıdır. Otomatik testler gerçek TikTok sunucusunu veya Android'in arka plan davranışını simüle etmez.
- Yayın hesabının kullanıcı adı doğru olmalı ve hesap test sırasında gerçekten LIVE olmalıdır.

## Testler

```sh
cd ~/dualarin-fazileti-live-ai/backend
python -m unittest discover -s tests -v
```
