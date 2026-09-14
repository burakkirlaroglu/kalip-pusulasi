"""Kalıp Pusulası'na toplu kart ekle — internet ve ek paket gerekmez.

Bu dosyayı main.py ile aynı klasöre koyup PyCharm'da Run yap.
Gönderdiğin 32 kart dosyanın içinde hazırdır.

Başka JSON dosyası için:
    python kaliplari_ekle.py yeni_kaliplar.json

Uygulamayı kapatıp scripti çalıştır; ardından main.py'yi yeniden aç.
Mevcut 'Biliyorum' durumları ve alternatif yazımlar korunur.
Aynı term tekrar eklenmez. Boş alanlar mevcut bilgiyi silmez.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict, replace
from pathlib import Path

try:
    from kalip_pusulasi.core import Word, normalize
    from kalip_pusulasi.storage import Store
except ModuleNotFoundError:
    print("Bu dosyayı uygulamadaki main.py ile aynı klasöre koyup yeniden çalıştır.", file=sys.stderr)
    raise SystemExit(1)

# Dosya belirtmeden Run yaptığında eklenecek hazır kartlar:
DEFAULT_CARDS = [{'term': 'I thought I could',
  'meaning': '… yapabileceğimi düşündüm / sanıyordum',
  'explanation': 'Geçmişte sahip olduğun bir beklenti veya inancı anlatır. I thought + I could + V1.',
  'example': 'I thought I could find a new job quickly.',
  'translation': 'Hızlıca yeni bir iş bulabileceğimi düşünmüştüm.',
  'aliases': ['thought I could', 'I thought we could', 'I thought you could']},
 {'term': "things didn't go the way I expected",
  'meaning': 'işler beklediğim gibi gitmedi',
  'explanation': 'Bir planın veya beklentinin gerçekleşmediğini doğal şekilde anlatmak için kullanılır.',
  'example': "Things didn't go the way I expected.",
  'translation': 'İşler beklediğim gibi gitmedi.',
  'aliases': ["didn't go the way I expected", 'things did not go the way I expected']},
 {'term': "I don't know what I should do",
  'meaning': 'ne yapmam gerektiğini bilmiyorum',
  'explanation': "Dolaylı soru yapısıdır. I don't know what + subject + verb sırası kullanılır.",
  'example': "I don't know what I should do next.",
  'translation': 'Bundan sonra ne yapmam gerektiğini bilmiyorum.',
  'aliases': ["I don't know what to do", "don't know what I should do", "I don't know what I can do"]},
 {'term': "I'm going through",
  'meaning': '… yaşıyorum / … döneminden geçiyorum',
  'explanation': 'Özellikle zor bir dönem, süreç veya deneyim yaşarken kullanılır.',
  'example': "I'm going through a difficult time.",
  'translation': 'Zor bir dönemden geçiyorum.',
  'aliases': ['I am going through', 'going through', 'went through', "I've been going through"]},
 {'term': 'I would like to',
  'meaning': '… yapmak isterim',
  'explanation': 'Bir isteği want to yapısından daha nazik şekilde ifade eder. Sonrasında V1 gelir.',
  'example': 'I would like to improve my English.',
  'translation': 'İngilizcemi geliştirmek isterim.',
  'aliases': ["I'd like to", 'would like to']},
 {'term': 'I wonder if',
  'meaning': 'acaba … mı / merak ediyorum …',
  'explanation': 'Bir şeyi kendi kendine merak ederken veya dolaylı şekilde sorarken kullanılır.',
  'example': 'I wonder if I can finish this tomorrow.',
  'translation': 'Acaba bunu yarın bitirebilir miyim?',
  'aliases': ['wonder if', 'I was wondering if']},
 {'term': "I wonder if I'll be able to",
  'meaning': 'acaba … yapabilecek miyim',
  'explanation': 'Gelecekte bir şeyi yapabilme imkanın olup olmayacağını düşünürken kullanılır.',
  'example': "I wonder if I'll be able to finish it tomorrow.",
  'translation': 'Acaba bunu yarın bitirebilecek miyim?',
  'aliases': ["wonder if I'll be able to", 'I wonder if I will be able to']},
 {'term': 'maybe I should',
  'meaning': 'belki … yapmalıyım / … yapsam mı',
  'explanation': 'Kendi kendine bir seçenek veya plan değerlendirirken kullanılır. Sonrasında V1 gelir.',
  'example': 'Maybe I should study English tonight.',
  'translation': 'Belki bu akşam İngilizce çalışmalıyım.',
  'aliases': ['maybe we should', 'perhaps I should']},
 {'term': 'I might',
  'meaning': 'belki … yaparım / … yapabilirim',
  'explanation': 'Kesin olmayan bir ihtimali anlatır. Might + V1 kullanılır.',
  'example': 'I might go there tomorrow.',
  'translation': 'Belki yarın oraya giderim.',
  'aliases': ['might', 'I might not']},
 {'term': "I'll probably",
  'meaning': 'muhtemelen … yapacağım',
  'explanation': 'Gelecekte gerçekleşmesini oldukça olası gördüğün bir şey için kullanılır.',
  'example': "I'll probably stay home tomorrow.",
  'translation': 'Muhtemelen yarın evde kalacağım.',
  'aliases': ['I will probably', "we'll probably"]},
 {'term': "I'm planning to",
  'meaning': '… yapmayı planlıyorum',
  'explanation': 'Geleceğe yönelik bir planı anlatır. Sonrasında V1 gelir.',
  'example': "I'm planning to study tomorrow morning.",
  'translation': 'Yarın sabah çalışmayı planlıyorum.',
  'aliases': ['I am planning to', 'planning to', 'I was planning to']},
 {'term': "I'm going to",
  'meaning': '… yapacağım / yapmayı düşünüyorum',
  'explanation': 'Önceden oluşmuş bir niyet veya plan için sık kullanılır. Sonrasında V1 gelir.',
  'example': "I'm going to watch the podcast again.",
  'translation': 'Podcasti tekrar izleyeceğim.',
  'aliases': ['I am going to', "we're going to", "I'm not going to"]},
 {'term': "I'm not sure if I'll",
  'meaning': '… yapıp yapmayacağımdan emin değilim',
  'explanation': 'Gelecekte bir şeyin gerçekleşip gerçekleşmeyeceğinden emin olmadığını anlatır. Buradaki '
                 "if, 'eğer' değil 'olup olmadığı' anlamındadır.",
  'example': "I'm not sure if I'll have enough time.",
  'translation': 'Yeterince zamanım olup olmayacağından emin değilim.',
  'aliases': ["I am not sure if I'll", "I'm not sure whether I'll", "not sure if I'll"]},
 {'term': "if I ..., I'll ...",
  'meaning': 'eğer … yaparsam/olursa, … yapacağım',
  'explanation': 'Gerçekçi bir gelecek ihtimali için kullanılır. If tarafında genellikle Present Simple, '
                 'sonuç tarafında will + V1 kullanılır.',
  'example': "If I have time, I'll study English.",
  'translation': 'Vaktim olursa İngilizce çalışacağım.',
  'aliases': ['if I', 'if we', 'if you']},
 {'term': 'if I ..., I would ...',
  'meaning': 'eğer … olsaydı/yapsaydım, … yapardım',
  'explanation': 'Hayali veya şu anda gerçek olmayan bir durum için kullanılır. If + Past Simple, would + '
                 'V1.',
  'example': 'If I had more time, I would study more.',
  'translation': 'Daha fazla vaktim olsaydı daha fazla çalışırdım.',
  'aliases': ['if I had', 'I would', "I'd"]},
 {'term': 'if I had ..., I would have ...',
  'meaning': 'eğer … yapmış olsaydım, … yapmış olurdum',
  'explanation': 'Geçmişte artık değiştirilemeyecek alternatif bir durumu anlatır. If + had + V3, would have '
                 '+ V3.',
  'example': 'If I had studied more, I would have passed the exam.',
  'translation': 'Daha fazla çalışmış olsaydım sınavı geçmiş olurdum.',
  'aliases': ['if I had', 'would have', "would've"]},
 {'term': 'despite being',
  'meaning': '… olmama/olmasına rağmen',
  'explanation': 'Despite sonrasında doğrudan normal bir cümle yerine noun veya V-ing kullanılabilir. '
                 'Despite being + adjective yaygın bir yapıdır.',
  'example': 'Despite being tired, I kept working.',
  'translation': 'Yorgun olmama rağmen çalışmaya devam ettim.',
  'aliases': ['despite being', 'in spite of being']},
 {'term': 'despite what',
  'meaning': '… olan/söylenen/düşünülen şeye rağmen',
  'explanation': 'Despite + what-clause yapısıdır. What ile başlayan bölüm isim gibi davranır.',
  'example': "Despite what people say, I think it's useful.",
  'translation': 'İnsanların söylediklerine rağmen bunun faydalı olduğunu düşünüyorum.',
  'aliases': ['despite what you think', 'despite what people say', 'despite what happened']},
 {'term': 'although',
  'meaning': '… olmasına rağmen / her ne kadar',
  'explanation': "Despite'tan farklı olarak although sonrasında tam bir cümle gelir: although + subject + "
                 'verb.',
  'example': 'Although I was tired, I kept working.',
  'translation': 'Yorgun olmama rağmen çalışmaya devam ettim.',
  'aliases': ['although', 'even though', 'though']},
 {'term': "I'm tired of + -ing",
  'meaning': '… yapmaktan yoruldum / bıktım',
  'explanation': 'Tired of sonrasında noun veya V-ing gelir.',
  'example': "I'm tired of waiting.",
  'translation': 'Beklemekten yoruldum.',
  'aliases': ['I am tired of', 'tired of', "I'm getting tired of"]},
 {'term': "I'm tired of being + V3",
  'meaning': '… yapılmaktan yoruldum / bıktım',
  'explanation': 'Tired of + passive gerund yapısıdır. Being + V3, eylemin sana yapıldığını gösterir.',
  'example': "I'm tired of being ignored.",
  'translation': 'Görmezden gelinmekten yoruldum.',
  'aliases': ['tired of being', "I'm tired of being", 'I am tired of being']},
 {'term': "I'm tired of being let down",
  'meaning': 'hayal kırıklığına uğratılmaktan yoruldum',
  'explanation': "Let someone down 'birini hayal kırıklığına uğratmak' demektir. Being let down bunun "
                 'passive halidir.',
  'example': "I'm tired of being let down by people I trust.",
  'translation': 'Güvendiğim insanlar tarafından hayal kırıklığına uğratılmaktan yoruldum.',
  'aliases': ['tired of being let down', 'being let down', "I've been let down"]},
 {'term': 'let someone down',
  'meaning': 'birini hayal kırıklığına uğratmak',
  'explanation': 'Someone yerine eylemden etkilenen kişi gelir: let me down, let him down, let them down.',
  'example': "I don't want to let my family down.",
  'translation': 'Ailemi hayal kırıklığına uğratmak istemiyorum.',
  'aliases': ['let me down', 'let him down', 'let her down', 'let them down', 'letting people down']},
 {'term': 'keep + -ing',
  'meaning': '… yapmaya devam etmek / sürekli … yapmak',
  'explanation': 'Bir eylemin devam ettiğini veya tekrar tekrar gerçekleştiğini anlatır. Keep + V-ing '
                 'kullanılır.',
  'example': 'I keep making the same mistake.',
  'translation': 'Sürekli aynı hatayı yapıyorum.',
  'aliases': ['keep doing', 'kept doing', 'keep trying', 'keep working', 'keep thinking']},
 {'term': 'I keep telling you',
  'meaning': 'sana sürekli söylüyorum / söyleyip duruyorum',
  'explanation': 'Bir şeyi daha önce birçok kez söylediğini vurgular. Bağlama göre ısrar veya hafif '
                 'kızgınlık taşıyabilir.',
  'example': 'I keep telling you to be careful.',
  'translation': 'Sana dikkatli olmanı söyleyip duruyorum.',
  'aliases': ['keep telling you', 'I kept telling you', "I've been telling you"]},
 {'term': 'tell someone to',
  'meaning': 'birine … yapmasını söylemek',
  'explanation': 'Tell + person + to + V1 yapısı kullanılır. Negatif hali tell someone not to + V1.',
  'example': 'I told him to wait.',
  'translation': 'Ona beklemesini söyledim.',
  'aliases': ['tell me to',
              'tell him to',
              'tell her to',
              'told me to',
              'told him to',
              'tell someone not to']},
 {'term': 'be meant to',
  'meaning': '… yapmak için tasarlanmış/amaçlanmış olmak veya … yapması beklenmek',
  'explanation': 'Bir şeyin amacı veya bir kişiden beklenen davranış için kullanılır. Be meant to + V1.',
  'example': 'This tool is meant to help developers.',
  'translation': 'Bu araç geliştiricilere yardımcı olmak için tasarlanmıştır.',
  'aliases': ['is meant to', 'are meant to', 'was meant to', 'were meant to', 'meant to']},
 {'term': 'at its heart',
  'meaning': 'özünde / temelinde / işin aslında',
  'explanation': 'Bir şeyin temel doğasını veya esasını açıklarken kullanılır.',
  'example': 'At its heart, AI is a tool.',
  'translation': 'Özünde yapay zeka bir araçtır.',
  'aliases': ['at its heart', 'at the heart of']},
 {'term': 'one could argue that',
  'meaning': 'şöyle bir görüş ileri sürülebilir / denilebilir ki',
  'explanation': 'Bir görüşü doğrudan kesin gerçek gibi söylemeden daha yumuşak şekilde ortaya koymak için '
                 'kullanılır.',
  'example': 'One could argue that AI makes developers more productive.',
  'translation': 'Yapay zekanın geliştiricileri daha üretken yaptığı ileri sürülebilir.',
  'aliases': ['one would argue that',
              'you could argue that',
              'some might argue that',
              'it could be argued that']},
 {'term': 'not at all',
  'meaning': 'hiç / hiç de',
  'explanation': 'Negatif bir ifadeyi güçlendirir.',
  'example': "I don't understand it at all.",
  'translation': 'Bunu hiç anlamıyorum.',
  'aliases': ['not at all', "don't understand it at all", "doesn't help at all"]},
 {'term': "for old times' sake",
  'meaning': 'eski günlerin hatırına',
  'explanation': 'Geçmişte birlikte yaşanan güzel zamanların hatırı için bir şey yapmayı ifade eden sabit '
                 'bir kalıptır.',
  'example': "Let's grab dinner for old times' sake.",
  'translation': 'Eski günlerin hatırına birlikte akşam yemeği yiyelim.',
  'aliases': ['for old times sake', "old times' sake", "for old time's sake"]},
 {'term': 'grab dinner',
  'meaning': 'bir şeyler yemeye / akşam yemeğine gitmek',
  'explanation': 'Günlük konuşmada eat/have dinner yerine daha rahat ve spontan bir ifade olarak '
                 'kullanılabilir.',
  'example': 'Do you want to grab dinner tonight?',
  'translation': 'Bu akşam bir şeyler yemeye gitmek ister misin?',
  'aliases': ['grab dinner', 'grab lunch', 'grab coffee', 'grab a drink']}]


def read_cards(path: Path | None) -> list[Word]:
    if path is None:
        payload = DEFAULT_CARDS
    else:
        if path.stat().st_size > 10_000_000:
            raise ValueError("JSON dosyası 10 MB'den küçük olmalı.")
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(payload, dict):
        payload = [payload] if "term" in payload else payload.get("words")
    if not isinstance(payload, list) or not 1 <= len(payload) <= 5000:
        raise ValueError("1–5000 kart içeren JSON listesi, tek kart veya {\"words\": [...]} bekleniyor.")
    cards = []
    for index, item in enumerate(payload, 1):
        try:
            cards.append(Word.from_dict(item))
        except ValueError as exc:
            raise ValueError(f"{index}. kart: {exc}") from exc
    return cards


def merge_card(old: Word, new: Word) -> Word:
    fields = {key: getattr(new, key) or getattr(old, key)
              for key in ("meaning", "explanation", "example", "translation")}
    aliases, keys = [], set()
    for alias in [*old.aliases, *new.aliases]:
        key = normalize(alias)
        if key not in keys:
            aliases.append(alias)
            keys.add(key)
    if len(aliases) > 40:
        raise ValueError(f"{old.term}: birleşen alternatif yazımlar 40'ı aşıyor; kısaltıp yeniden dene.")
    return replace(old, term=new.term, aliases=aliases, **fields)


def import_cards(store: Store, cards: list[Word]) -> tuple[int, int, int]:
    existing = {normalize(card.term): card for card in store.words()}
    merged = {}
    for card in cards:
        key = normalize(card.term)
        old = merged.get(key, existing.get(key))
        merged[key] = merge_card(old, card) if old is not None else card
    added = sum(key not in existing for key in merged)
    changed = sum(key in existing and asdict(card) != asdict(existing[key])
                  for key, card in merged.items())
    unchanged = len(merged) - added - changed
    pending = [card for key, card in merged.items()
               if key not in existing or asdict(card) != asdict(existing[key])]
    # Store validates the complete batch, then commits it in one transaction.
    store.upsert(pending, merge=True)
    return added, changed, unchanged


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kalıpları yerel uygulamaya topluca ekler.")
    parser.add_argument("json_file", nargs="?", type=Path,
                        help="İsteğe bağlı JSON/TXT dosyası. Verilmezse içindeki 32 kartı kullanır.")
    parser.add_argument("--db", type=Path, default=None,
                        help="İsteğe bağlı SQLite yolu; varsayılan uygulamanın kendi veritabanıdır.")
    args = parser.parse_args(argv)
    store = None
    try:
        # Invalid input is rejected before opening or creating any database.
        cards = read_cards(args.json_file)
        store = Store(args.db.expanduser() if args.db else None)
        added, changed, unchanged = import_cards(store, cards)
        print(f"Tamamlandı: {added} yeni kart, {changed} güncellenen, {unchanged} zaten aynı.")
        print(f"Toplam kart: {len(store.words())}")
        print(f"Veritabanı: {store.path}")
        print("main.py'yi yeniden aç; kartlar Kelimelerim bölümünde görünecek.")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Aktarma tamamlanamadı: {exc}", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    raise SystemExit(main())
