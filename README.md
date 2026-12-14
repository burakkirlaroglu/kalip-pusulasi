# Kalıp Pusulası — Python / Mac

Apple TV izlerken kaydettiğin İngilizce kelime ve kalıpları gösteren, **varsayılan olarak tamamen offline çalışan** masaüstü uygulaması. 40 başlangıç kartı; Türkçe anlam, kısa açıklama ve örnek cümle içerir.

Üç aşamalı bir öğrenme akışı sunar:

- **Yakala:** Apple TV'yi canlı ekran okuma ile ya da bir `.srt`/`.vtt` dosyasıyla izlerken kalıpları otomatik yakala.
- **Anlama:** kalıbın filmde geçtiği önceki/şimdiki/sonraki altyazıyı incele; istersen isteğe bağlı bir AI sağlayıcısından bağlama özel açıklama al.
- **Alıştırma:** Hızlı tekrar, Kelime Laboratuvarı (kategoriye göre pratik) ve kelime aileleri ile aktif olarak hatırla.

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

Paketleri ilk kurarken internet gerekir. Sonrasında interneti kapatabilirsin; API anahtarı, hesap, Ollama, Tesseract, Docker veya ayrı bir sunucu gerekmez. **AI ile bağlam analizi tamamen isteğe bağlıdır** — aşağıdaki "AI ile bağlam analizi" bölümüne bakmadığın sürece uygulama hiçbir ağ isteği yapmaz.

**Canlı ekran okuma: macOS 14 Sonoma veya daha yeni sürüm gerekir.** Hızlı tekrar, Kelime Laboratuvarı ve altyazı dosyası özellikleri Mac ekran API'sini kullanmaz. Python 3.13/3.14 bu teslimatta hedeflenmedi; kolay kurulum için 3.12 seç.

## Hemen dene

- **Hızlı tekrar → Bir kart getir:** anlamı hatırla, ardından karttaki Anlamı göster'e bas.
- **Otomatik tekrar:** her 12 saniyede bir kart gösterilir; 6. saniyede cevabı açılır. Süreyi değiştirebilirsin.
- **Biliyorum:** kartı tekrar listesinden çıkarır. Kelimelerim'den geri alabilirsin.
- **Tekrar:** hızlı tekrarda kartı birkaç kart sonra tekrar getirir.
- **Üstte küçük pencereyi aç:** kartı film yanında tutar. Başlık çubuğundan sürükle.
- **Tam Sayfa Çalış:** ("Filmle tekrar" ve "Altyazı dosyası" sekmelerinde) yakalanan kalıp için ayrı, büyük bir çalışma penceresi açar — bkz. "Tam Sayfa Çalışma (Study Mode)".

## Apple TV ile kullan

1. Apple TV'yi aç, filmi **İngilizce altyazıyla** oynat. İlk denemede tam ekran yerine pencere modunu kullan.
2. **Filmle tekrar → Pencereleri bul / yenile** düğmesine bas.
3. Mac izin isterse **Sistem Ayarları → Gizlilik ve Güvenlik → Ekran Kaydı** bölümünden uygulamayı çalıştıran **PyCharm / Python / Terminal** için izin ver. Başlık bazı macOS sürümlerinde “Ekran ve Sistem Sesi Kaydı” olabilir; bu uygulama ses almaz. Mac yeniden başlatmanı isterse PyCharm'ı tamamen kapatıp aç.
4. Açılır listeden **TV — …** penceresini seç. Birden çok TV penceresi varsa filmi göstereni seç.
5. **Takibi başlat** düğmesine bas. Altta gördüğün kesitte altyazının tamamı yer almalı; gerekirse sürgüyü sola çek.
6. **Üstte küçük pencereyi aç** düğmesine bas. Film akarken kelime kartları burada gösterilir. İstersen bunun yerine (veya aynı anda) **Tam Sayfa Çalış** ile ayrı bir çalışma penceresi de açabilirsin.

Program yalnızca seçtiğin pencereyi yakalar; kendi kart penceresini listeye almaz. Film penceresini taşıyabilirsin. Tam ekrana geçince yeni pencere kimliği oluşursa veya pencereyi kapatıp açarsan **Pencereleri yenile** ile yeniden seç. İlk sürümde macOS'un ayrı tam ekran masaüstü üzerinde kartın görünmesi garanti değildir; pencere modu önerilir.

Ekran yaklaşık **1,5 saniyede bir** okunur. Çok kısa görünen altyazılar veya OCR hataları nedeniyle bazı eşleşmeler kaçabilir. Önce tek bir kalıbın geçtiği sahnede kontrol et.

### Önizleme siyahsa veya yazı okunamıyorsa

- Önce seçili pencereyi, İngilizce altyazıyı, Mac iznini ve kesit ayarını kontrol et.
- Apple TV'nin korumalı içeriği görüntü yakalamayı engelleyebilir. **Bu uygulama içerik korumasını aşmaz.** Native/offline olması bu sınırlamayı kaldırmaz.
- Bu durumda **Altyazı dosyası** sekmesini kullan. Filme uygun bir İngilizce `.srt` / `.vtt` dosyası seç, Apple TV'de görünen süreyi yaz, **Süreyi eşle → Başlat** de.
- SRT modu Apple TV oynatımını otomatik takip etmez. Filmde duraklatınca burayı da duraklat; ileri sarınca saati eşle. Gerekirse ±5 saniye düğmelerini kullan.
- Yalnızca programı denemek için paketteki **demo.srt** yeterlidir. 0. saniyede “despite”, 7. saniyede “as well” kartı gelir; gerçek bir film altyazısı değildir.

## Tam Sayfa Çalışma (Study Mode)

"Filmle tekrar" veya "Altyazı dosyası" sekmesindeki **Tam Sayfa Çalış** düğmesi, yakalanan kalıp için ayrı, büyütülebilir bir çalışma penceresi açar. Bu pencere:

- ana pencereden **bağımsızdır** — kapatman Filmle tekrar/Altyazı takibini durdurmaz, ana pencereyi de kapatmaz; tekrar açtığında aynı pencere öne gelir (kopya pencere açılmaz).
- üstte o an izlenen altyazıyı (önceki/şimdiki/sonraki satır) canlı gösterir; bu, o an ekranda akan altyazıdır ve seçtiğin kartla birlikte güncellenmeye devam eder.
- altta, yakalanan kalıp için zengin bir öğrenme kartı gösterir: anlam, açıklama, örnek cümle, varsa **kelime ailesi** ve **ilişkili kullanımlar**.
- **← Önceki / Sonraki → / Biliyorum** düğmeleriyle yakalanan kalıplar arasında gezinebilirsin; yeni bir altyazı geldiğinde incelemekte olduğun kart aniden değişmez.

## AI ile bağlam analizi (opsiyonel)

Tam Sayfa Çalışma penceresinde **"AI ile bağlamı açıkla"** düğmesi, seçili kalıbın *o cümledeki* kullanımını (anlam, dil bilgisi rolü, neden bu yapının kullanıldığı, kısa Türkçe açıklama, 1-2 benzer örnek) bir AI sağlayıcısına sorar. Bu özellik:

- **tamamen isteğe bağlıdır** ve yalnızca bu düğmeye bastığında çalışır; canlı ekran okuma, altyazı takibi veya kart eşleştirme sırasında **hiçbir zaman** otomatik çağrılmaz.
- OpenAI, Claude (Anthropic) veya Ollama/yerel model arasından seçim sunar; pencere üzerindeki **AI Sağlayıcı** açılır listesinden seçilir ve seçimin hangi sağlayıcının **yapılandırılı** olduğu (API anahtarı var mı) yanında gösterilir. Yapılandırılmamış bir sağlayıcı seçilirse net bir Türkçe hata mesajı gösterilir — sessizce başka bir sağlayıcıya geçilmez.
- ayarlar `.env` dosyasından okunur. Kurmak için proje kökündeki `.env.example` dosyasını `.env` olarak kopyala ve kullanmak istediğin sağlayıcının satırlarını doldur:

  ```text
  OPENAI_API_KEY=
  OPENAI_MODEL=
  ANTHROPIC_API_KEY=
  ANTHROPIC_MODEL=
  OLLAMA_BASE_URL=http://localhost:11434
  OLLAMA_MODEL=
  ```

  `.env` dosyası **asla** paylaşma veya commit'leme; `.gitignore` içinde zaten hariç tutulmuştur. Hiçbirini doldurmazsan uygulama sorunsuz, tamamen offline çalışmaya devam eder.
- sonuçlar aynı kalıp + aynı bağlam + aynı sağlayıcı/model için önbelleğe alınır, böylece aynı kullanımı tekrar açtığında sağlayıcı tekrar çağrılmaz.
- ağ isteği/gecikme arayüzü kilitlemez; analiz arka planda çalışırken pencerede kısa bir "AI analiz ediliyor…" göstergesi belirir.

Ayrıca **Bağlamlar → Film bağlamlarını aç** menüsündeki eski **"AI ile açıkla"** düğmesi hâlâ mevcuttur, fakat bu, gerçek bir sağlayıcıya bağlı değildir — offline bir yer tutucu mesaj gösterir. Gerçek AI analizi için Tam Sayfa Çalışma penceresini kullan.

## Film bağlamları

**Bağlamlar → Film bağlamlarını aç** menüsü, bir kalıbın filmlerde/altyazılarda geçtiği tüm kayıtlı kullanımları listeler: soldan bir kart seç, sağda o kullanımın önceki/şimdiki/sonraki altyazı satırlarını ve eşleşen metni gör. Liste kalıba veya Türkçe anlama göre aranabilir ve 50'şer satır sayfalanır. Bu pencere, canlı yakalamada veya SRT oynatımında zaten kaydedilmiş kayıtları kullanır; dosyayı yeniden işlemez.

## Kelime Laboratuvarı

**Kelime Laboratuvarı** sekmesi, "Hızlı tekrar"dan bağımsız, kategoriye göre hedefli pratik sunar:

- **Kategori** açılır listesinden Fiil / İsim / Sıfat / Zarf / Kalıp (Phrase) seçip o gruptan rastgele kart çekebilirsin. "Kalıp" filtresi dil bilgisi kategorisinden bağımsız ayrı bir işarettir — bir kart hem "Fiil" hem "Kalıp" olabilir (örn. bir deyimsel fiil).
- **Biliyorum** işaretlenen kartlar bu pratikten otomatik çıkar; geri almak için Kelimelerim'i kullan.
- Cevabı açtığında, kartın varsa **kelime ailesi** ve **ilişkili kullanımlar** bilgisi de gösterilir.
- Bu bölümde puan, seri (streak) veya zamanlanmış tekrar (spaced repetition) yoktur — sadece rastgele, hedefli kart çekimi.

## Kelime ekle ve düzenle

**Kelimelerim** bölümüne JSON yapıştırırsın: tek kart için bir JSON nesnesi `{...}`, birden çok kart için bir liste `[{...}, {...}]`. Sohbetten kopyalanan ```` ```json ```` blokları da doğrudan kabul edilir.

Minimum bir kart:

```json
{
  "term": "give it a try",
  "meaning": "bir denemek / şans vermek",
  "explanation": "Sonuçtan emin olmasan da denemeyi önerir.",
  "example": "I'm not sure, but I'll give it a try.",
  "translation": "Emin değilim ama bir deneyeceğim.",
  "aliases": ["gave it a try", "giving it a try"]
}
```

Desteklenen tüm alanlar: `term`, `meaning`, `explanation`, `example`, `translation`, `aliases`, `known`, `category`, `is_phrase`, `word_family`, `related_usages`.

- `category`: `""`, `"verb"`, `"noun"`, `"adjective"` veya `"adverb"` — Kelime Laboratuvarı'nın kategori filtresini besler.
- `is_phrase`: `true`/`false` — dil bilgisi kategorisinden bağımsız; bir deyimsel fiil hem `category: "verb"` hem `is_phrase: true` olabilir.
- `word_family` (isteğe bağlı): aynı kökten türeyen diğer biçimleri gösterir, örn. `succeed` → `success` → `successful` → `successfully`. Sadece gerçekten var olan biçimleri ekle; eksik roller boş bırakılır. Bu bilgi salt referans amaçlıdır — otomatik olarak yeni kart oluşturmaz:

  ```json
  "word_family": {
    "verb": {"term": "succeed"},
    "noun": {"term": "success"},
    "adjective": {"term": "successful"},
    "adverb": {"term": "successfully"}
  }
  ```

- `related_usages` (isteğe bağlı): aynı ifadenin kalıp/dil bilgisi varyantlarını listeler, örn. `used to` / `be used to` / `get used to`:

  ```json
  "related_usages": [
    {
      "title": "get used to",
      "pattern": "get used to + -ing",
      "meaning": "bir şeye alışmak (süreç)",
      "example": "I'm getting used to living here.",
      "translation": "Burada yaşamaya alışıyorum."
    }
  ]
  ```

Genel kurallar:

- Yalnızca kelime yazabilirsin; diğer alanlar boş kalabilir. **Bilinmeyen kelimelere otomatik çeviri/açıklama üretilmez.** Tam offline olmak için kart içerikleri önceden hazırlanır.
- Aynı `term`'ü yeniden gönderirsen o karttaki alanlar güncellenir; JSON'da göndermediğin alanlar mevcut değerini korur.
- Bir seferde 1–5000 kart ekleyebilirsin; liste geçersizse (bilinmeyen alan, hatalı JSON, yinelenen `term`, vb.) **hiçbir kart kaydedilmez** — tüm liste ya birlikte kabul edilir ya da hiçbiri.
- Listeden bir satır seçip **Düzenle** diyerek mevcut içeriği JSON olarak yukarı alabilirsin. `term`'ü değiştirmen yeni bir kart ekler; eskisini istersen silebilirsin.
- Eşleşme büyük/küçük harfe duyarsızdır ve tam kelime/öbek sınırlarını gözetir. Örneğin “bow”, “rainbow” içinde eşleşmez. Fiil çekimleri otomatik üretilmez; `aliases` ile ekle.
- **Kartları dışa aktar / içe aktar** ile kartlarını taşıyabilirsin. İçe aktarma mevcut listeyle birleştirir; aynı `term`'lerin bilgisi ve Biliyorum durumu yedekten güncellenir. Film bağlamları (occurrence kayıtları) dışa aktarmaya dahil değildir.

## Verilerin nerede?

Mac'te:

```text
~/Library/Application Support/KalipPusulasi/words.sqlite3
```

Bu dosyada kelimeler, kart açıklamaları, kelime aileleri/ilişkili kullanımlar, biliniyor durumu, film bağlamları (occurrence kayıtları) ve AI analiz önbelleği tutulur. Projeyi kapatmak ya da başka klasöre taşımak bunları silmez. İlk açılışta 40 kart yüklenir; sildiğin kartlar sonraki açılışta kendiliğinden geri gelmez.

**Gizlilik davranışı:** Seçilen pencerenin görüntüsü kısa süre RAM'de bulunur; alt kesiti Apple Vision'a aynı cihazda verilir. Görüntü, ses veya film diyaloğu dosyaya/veritabanına yazılmaz. Altyazı önizlemesi ve okunan metin yalnızca RAM'de tutulur. Durdur düğmesi yeni yakalamaları durdurur; başlamış bir istek tamamlanabilir ancak sonucu gösterilmez. Pencere görüntüsü başka bir servise gönderilmez; uygulama kodunda telemetri, otomatik güncelleme veya gizli/otomatik ağ çağrısı yoktur. Tek ağ çağrısı yolu, açıkça "AI ile bağlamı açıkla" dediğinde seçtiğin sağlayıcıya (OpenAI/Claude/Ollama) gidendir — o istekte yalnızca seçtiğin kalıp ve o an incelediğin altyazı bağlamı gönderilir.

## Proje yapısı

| Dosya | Görevi |
|---|---|
| `main.py` | PyCharm'dan çalıştıracağın giriş noktası |
| `kalip_pusulasi/app.py` | PySide6 masaüstü arayüzü, sekmeler ve zamanlama |
| `kalip_pusulasi/widgets.py` | Sekmeler arası paylaşılan Qt bileşenleri (kart, kelime ailesi/ilişkili kullanım panelleri, bağlam anlık görüntüsü) |
| `kalip_pusulasi/vocabulary_lab.py` | Kelime Laboratuvarı sekmesi (kategoriye göre pratik) |
| `kalip_pusulasi/contexts_window.py` | Film bağlamları penceresi |
| `kalip_pusulasi/study_mode.py` | Tam Sayfa Çalışma penceresi |
| `kalip_pusulasi/ai_analysis.py` | Film bağlamları penceresindeki offline "AI ile açıkla" arayüzü |
| `kalip_pusulasi/ai_providers.py` | Tam Sayfa Çalışma'nın isteğe bağlı OpenAI / Claude / Ollama entegrasyonu |
| `kalip_pusulasi/mac_capture.py` | ScreenCaptureKit ile pencere yakalama, Vision ile metin okuma |
| `kalip_pusulasi/worker.py` | Ekran işlerini arayüzü kilitlemeden çalıştırma |
| `kalip_pusulasi/core.py` | Kart modeli, kelime eşleştirme, tekrar sırası, SRT/VTT ayrıştırma |
| `kalip_pusulasi/occurrence_tracker.py` | Film bağlamlarının kaydedilmesi ve gösterim sırası |
| `kalip_pusulasi/storage.py` | SQLite, JSON yedekleri, AI analiz önbelleği |
| `kalip_pusulasi/starter_words.json` | Düzenlenebilir başlangıç kartları; sadece ilk açılışta yüklenir |
| `.env.example` | AI sağlayıcı ayarları için şablon (gerçek `.env` asla commit'lenmez) |
| `tests/` | Eşleştirme, veritabanı, Study Mode ve gerçek Qt arayüz testleri |

## Doğrulama ve sınırlar

Kart eşleştirme, veritabanı/göç (migration), içe/dışa aktarma, zamanlı altyazı, arka plan işçisi, Kelime Laboratuvarı, Tam Sayfa Çalışma ve AI sağlayıcı entegrasyonu (sahte/kayıt tutan sağlayıcılarla, gerçek ağ çağrısı yapılmadan) geniş bir otomatik test setiyle kontrol edilir. Gerçek Qt arayüzü ekran gerektirmeyen (`offscreen`) modda çalıştırılarak da doğrulanır.

**Gerçek macOS ScreenCaptureKit / Vision çağrıları, izin ekranı, Apple TV DRM davranışı ve gerçek OpenAI/Claude/Ollama uçları burada uçtan uca test edilmedi.** Mac üzerinde çalıştırdığında ekran yakalama entegrasyonu, gerçek bir API anahtarı girdiğinde ise AI entegrasyonu ilk kez doğrulanacak. Bir hata olursa PyCharm konsolundaki hatayı veya uygulamadaki durum mesajını paylaşman yeterli.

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
- [OpenAI Python SDK](https://github.com/openai/openai-python)
- [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python)
- [Ollama API](https://github.com/ollama/ollama/blob/main/docs/api.md)
