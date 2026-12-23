# Entegrasyon planı

1. **MVP paneli:** Bu HTML prototipi; mobil ve masaüstü tarayıcı.
2. **Salt-okunur LIVE köprüsü:** Ayrı Python servisi + TikTokLive (resmi olmayan açık kaynak). Yalnızca gerekli olaylar: yorum, takip, hediye, izleyici sayısı. Bağlantı kopması, yeniden bağlanma ve veri doğrulama testleri.
3. **Gerçek zamanlı panel:** WebSocket/SSE üzerinden olayları panele aktar. Gerçek veri olmayan metrikler — olarak kalmalı.
4. **Etkileşim asistanı:** Yorumları sınıflandır, dua isteklerini moderasyon kuyruğuna al, yanıt taslakları üret. Kullanıcı onayı olmadan TikTok'a mesaj gönderme.
5. **İçerik ve ses:** Kaynaklı dua/hadis kütüphanesi; isteğe bağlı tarayıcı TTS. Kendi sesin yayında ana ses olarak kalır.
6. **Senkronizasyon:** Ücretsiz self-hosted küçük backend; Android ve bilgisayar aynı panel verisini görür.

Not: TikTok'un resmi LIVE API'si olmadığı için üçüncü taraf bağlantı resmi entegrasyon değildir ve süreklilik garantisi yoktur. Platform kuralları ve ilgili lisans yükümlülükleri geliştirmeden önce kontrol edilmelidir.
Kaynak incelemesi: https://github.com/isaackogan/TikTokLive