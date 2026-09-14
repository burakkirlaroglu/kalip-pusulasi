# Kalıp Pusulası — Python / Mac

Apple TV izlerken kaydettiğin İngilizce kelime ve kalıpları gösteren, **kullanım sırasında tamamen offline çalışan** masaüstü uygulaması. 40 başlangıç kartı; Türkçe anlam, kısa açıklama ve örnek cümle içerir.

## PyCharm'da başlat

1. ZIP'i çıkart. İçindeki `kalip-pusulasi-python` klasörünü PyCharm ile aç.
2. Proje için **Python 3.11 veya 3.12** kullanan bir virtualenv seç/oluştur. M1 Mac'te mümkünse ARM64 Python kullan.
3. PyCharm'ın Terminal bölümünde, proje klasöründe çalıştır:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. `main.py` dosyasına sağ tıkla → **Run 'main'**. Alternatif:

   ```bash
   python main.py
   ```

Paketleri ilk kurarken internet gerekir. Sonrasında interneti kapatabilirsin; API anahtarı, hesap, Ollama, Tesseract, Docker veya ayrı bir sunucu gerekmez.

**Canlı ekran okuma: macOS 14 Sonoma veya daha yeni sürüm gerekir.** Hızlı tekrar ve altyazı dosyası özellikleri Mac ekran API'sini kullanmaz. Python 3.13/3.14 bu teslimatta hedeflenmedi; kolay kurulum için 3.12 seç.

## Hemen dene

- **Hızlı tekrar → Bir kart getir:** anlamı hatırla, ardından karttaki Anlamı göster'e bas.
- **Otomatik tekrar:** her 12 saniyede bir kart gösterilir; 6. saniyede cevabı açılır. Süreyi değiştirebilirsin.
- **Biliyorum:** kartı tekrar listesinden çıkarır. Kelimelerim'den geri alabilirsin.
- **Tekrar:** hızlı tekrarda kartı birkaç kart sonra tekrar getirir.
- **Üstte küçük pencereyi aç:** kartı film yanında tutar. Başlık çubuğundan sürükle.

## Apple TV ile kullan

1. Apple TV'yi aç, filmi **İngilizce altyazıyla** oynat. İlk denemede tam ekran yerine pencere modunu kullan.
2. **Filmle tekrar → Pencereleri bul / yenile** düğmesine bas.
3. Mac izin isterse **Sistem Ayarları → Gizlilik ve Güvenlik → Ekran Kaydı** bölümünden uygulamayı çalıştıran **PyCharm / Python / Terminal** için izin ver. Başlık bazı macOS sürümlerinde “Ekran ve Sistem Sesi Kaydı” olabilir; bu uygulama ses almaz. Mac yeniden başlatmanı isterse PyCharm'ı tamamen kapatıp aç.
4. Açılır listeden **TV — …** penceresini seç. Birden çok TV penceresi varsa filmi göstereni seç.
5. **Takibi başlat** düğmesine bas. Altta gördüğün kesitte altyazının tamamı yer almalı; gerekirse sürgüyü sola çek.
6. **Üstte küçük pencereyi aç** düğmesine bas. Film akarken kelime kartları burada gösterilir.

Program yalnızca seçtiğin pencereyi yakalar; kendi kart penceresini listeye almaz. Film penceresini taşıyabilirsin. Tam ekrana geçince yeni pencere kimliği oluşursa veya pencereyi kapatıp açarsan **Pencereleri yenile** ile yeniden seç. İlk sürümde macOS'un ayrı tam ekran masaüstü üzerinde kartın görünmesi garanti değildir; pencere modu önerilir.

Ekran yaklaşık **1,5 saniyede bir** okunur. Çok kısa görünen altyazılar veya OCR hataları nedeniyle bazı eşleşmeler kaçabilir. Önce tek bir kalıbın geçtiği sahnede kontrol et.

### Önizleme siyahsa veya yazı okunamıyorsa

- Önce seçili pencereyi, İngilizce altyazıyı, Mac iznini ve kesit ayarını kontrol et.
- Apple TV'nin korumalı içeriği görüntü yakalamayı engelleyebilir. **Bu uygulama içerik korumasını aşmaz.** Native/offline olması bu sınırlamayı kaldırmaz.
- Bu durumda **Altyazı dosyası** sekmesini kullan. Filme uygun bir İngilizce `.srt` / `.vtt` dosyası seç, Apple TV'de görünen süreyi yaz, **Süreyi eşle → Başlat** de.
- SRT modu Apple TV oynatımını otomatik takip etmez. Filmde duraklatınca burayı da duraklat; ileri sarınca saati eşle. Gerekirse ±5 saniye düğmelerini kullan.
- Yalnızca programı denemek için paketteki **demo.srt** yeterlidir. 0. saniyede “despite”, 7. saniyede “as well” kartı gelir; gerçek bir film altyazısı değildir.

## Kelime ekle ve düzenle

**Kelimelerim** bölümünde her satır için:

```text
kalıp | Türkçesi | kısa açıklama | İngilizce örnek | örneğin Türkçesi
```

Örnek:

```text
in spite of | …-e rağmen | Ardından isim veya -ing gelir. | In spite of the rain, I went out. | Yağmura rağmen dışarı çıktım.
figure out | çözmek / anlamak | Düşünerek bir sonuca varmak. | I figured out the problem. | Sorunu çözdüm.
```

İsteğe bağlı 6. alana alternatif yazımları noktalı virgülle ekleyebilirsin:

```text
figure out | çözmek | Bir sorunu anlamak. | I figured it out. | Çözdüm. | figured out; figures out; figuring out
```

- Yalnızca kelime yazabilirsin; anlamı boş kalır. **Bilinmeyen kelimelere otomatik çeviri/açıklama üretilmez.** Tam offline olmak için kart içerikleri önceden hazırlanır.
- Aynı kalıbı yeniden eklersen dolu alanlar güncellenir; boş alanlar mevcut bilgiyi korur.
- Listeden bir satır seçip **Düzenle** diyerek mevcut içeriği yukarı alabilirsin. Kalıbın adını değiştirmen yeni bir kart ekler; eskisini istersen silebilirsin.
- Eşleşme büyük/küçük harfe duyarsızdır ve tam kelime sınırlarını gözetir. Örneğin “bow”, “rainbow” içinde eşleşmez. Her fiil çekimi otomatik üretilmez; alternatif yazımları ekle.
- **Yedek indir / Yedek yükle** ile kartlarını taşıyabilirsin. Önceki HTML sürümünden alınan kelime JSON yedekleri de yüklenebilir. İçe aktarma mevcut listeyle birleştirir; aynı kalıpların anlamı ve biliniyor durumu yedekten güncellenir. Günlük sayaç yedeğe dahil değildir.

## Verilerin nerede?

Mac'te:

```text
~/Library/Application Support/KalipPusulasi/words.sqlite3
```

Bu dosyada kelimeler, kart açıklamaları, biliniyor durumu ve gün bazında karşılaştığın kartlar tutulur. Projeyi kapatmak ya da başka klasöre taşımak bunları silmez. İlk açılışta 40 kart yüklenir; sildiğin kartlar sonraki açılışta kendiliğinden geri gelmez.

**Gizlilik davranışı:** Seçilen pencerenin görüntüsü kısa süre RAM'de bulunur; alt kesiti Apple Vision'a aynı cihazda verilir. Görüntü, ses veya film diyaloğu dosyaya/veritabanına yazılmaz. Altyazı önizlemesi ve okunan metin yalnızca RAM'de tutulur. Durdur düğmesi yeni yakalamaları durdurur; başlamış bir istek tamamlanabilir ancak sonucu gösterilmez. Pencere görüntüsü başka bir servise gönderilmez; uygulama kodunda ağ istemcisi, telemetri, uzak model, otomatik güncelleme veya dış servis çağrısı yoktur.

## Proje yapısı

| Dosya | Görevi |
|---|---|
| `main.py` | PyCharm'dan çalıştıracağın giriş noktası |
| `kalip_pusulasi/app.py` | PySide6 masaüstü arayüzü, kartlar ve zamanlama |
| `kalip_pusulasi/mac_capture.py` | ScreenCaptureKit ile pencere yakalama, Vision ile metin okuma |
| `kalip_pusulasi/worker.py` | Ekran işlerini arayüzü kilitlemeden çalıştırma |
| `kalip_pusulasi/core.py` | Kelime eşleştirme, tekrar sırası, SRT/VTT ayrıştırma |
| `kalip_pusulasi/storage.py` | SQLite ve JSON yedekleri |
| `kalip_pusulasi/starter_words.json` | Düzenlenebilir başlangıç kartları; sadece ilk açılışta yüklenir |
| `tests/` | Eşleştirme, veritabanı ve gerçek Qt arayüz testleri |

## Doğrulama ve sınırlar

Teslim sırasında **14 otomatik test geçti**. Gerçek Qt arayüzü Linux'ta ekran gerektirmeyen modda açıldı ve görsel olarak incelendi. Kartlar, düğmeler, kalıcı kayıt, içe/dışa aktarma, zamanlı altyazı, arka plan işçisi ve eski sonuçların elenmesi test edildi. Ekran işçisinin testinde sahte bir Mac veri kaynağı kullanıldı.

**Gerçek macOS ScreenCaptureKit / Vision çağrıları, izin ekranı ve Apple TV DRM davranışı burada uçtan uca test edilmedi.** Mac üzerinde çalıştırdığında bu entegrasyon ilk kez doğrulanacak. Bir hata olursa PyCharm konsolundaki hatayı veya uygulamadaki durum mesajını paylaşman yeterli.

Testleri çalıştırmak istersen:

```bash
python -m unittest discover -s tests -v
```

Arayüzsüz test ortamında:

```bash
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

Dayanılan API belgeleri:

- [Apple ScreenCaptureKit / SCScreenshotManager](https://developer.apple.com/documentation/screencapturekit/scscreenshotmanager)
- [Apple Vision metin tanıma](https://developer.apple.com/documentation/vision/recognizing-text-in-images)
- [PyObjC ScreenCaptureKit köprüsü](https://pyobjc.readthedocs.io/en/latest/apinotes/ScreenCaptureKit.html)
- [PyObjC Vision köprüsü](https://pyobjc.readthedocs.io/en/latest/apinotes/Vision.html)
