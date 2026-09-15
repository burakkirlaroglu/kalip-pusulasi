"""Uygulamayı kapatın; bu dosyayı JSON dosyalarıyla aynı klasörde çalıştırın.
python kartlari_guncelle.py [isteğe_bağlı_veritabanı_yolu]
"""
import json
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

FIELDS = ('term', 'meaning', 'explanation', 'example', 'translation', 'aliases')
ROOT = Path(__file__).resolve().parent


def normalize(text):
    text = unicodedata.normalize('NFKC', text).lower().replace('’', "'").replace('‘', "'")
    return re.sub(r'\s+', ' ', re.sub(r"[^a-z0-9']", ' ', text)).strip()


def same(row, card):
    return all(row[k] == card[k] for k in FIELDS)


def default_path():
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/KalipPusulasi/words.sqlite3'
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home()/'.local/share'))) / 'KalipPusulasi/words.sqlite3'


def main():
    path = (Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else default_path()).resolve()
    if not path.is_file():
        raise RuntimeError(f'Veritabanı bulunamadı: {path}')
    source = json.loads((ROOT/'kartlar_orijinal.json').read_text(encoding='utf-8'))
    edited = json.loads((ROOT/'kartlar_duzenlenmis.json').read_text(encoding='utf-8'))
    changes = {card['id']: card for card in edited}
    if len(changes) != len(edited) or not set(changes) <= {c['id'] for c in source}:
        raise RuntimeError('JSON kart kimlikleri tutarsız.')
    keys = [normalize(c['term']) for c in edited]
    if len(keys) != len(set(keys)):
        raise RuntimeError('Düzenlenmiş kartlarda tekrarlanan ad var.')
    for card in edited:
        for field in FIELDS[:-1]:
            if not isinstance(card[field], str):
                raise RuntimeError(f'Geçersiz alan: {field}')
        if not isinstance(card['aliases'], list) or not all(isinstance(a,str) for a in card['aliases']):
            raise RuntimeError('Geçersiz aliases.')

    db = sqlite3.connect(path.as_uri()+'?mode=rw', uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        # Her çalıştırmada işlemden önce tam SQLite yedeği.
        backup_dir = path.parent/'kart_yedekleri'
        backup_dir.mkdir(exist_ok=True)
        backup = backup_dir/f'kartlar_{datetime.now():%Y%m%d_%H%M%S_%f}.sqlite3'
        dest = sqlite3.connect(backup)
        try:
            db.backup(dest)
        finally:
            dest.close()
        db.execute('BEGIN IMMEDIATE')
        existing = {}
        for row in db.execute('SELECT * FROM words'):
            item = dict(row)
            item['aliases'] = json.loads(item['aliases'])
            existing[normalize(item['term'])] = item
        updates, removals = [], []
        for old in source:
            new = changes.get(old['id'])
            row = existing.get(normalize(old['term']))
            if row is None and new is not None:
                row = existing.get(normalize(new['term']))
            if row is None:
                # Kullanıcının bu arada sildiği kartı yeniden oluşturma.
                continue
            if new is not None and same(row, new):
                continue
            if not same(row, old):
                raise RuntimeError(
                    f"'{row['term']}' kartı gönderdiğin yedekten sonra değişmiş. "
                    'İşlem geri alındı; yeni dışa aktarımı paylaş.'
                )
            if new is None:
                removals.append(row['id'])
            else:
                target = existing.get(normalize(new['term']))
                if target is not None and target['id'] != row['id']:
                    raise RuntimeError(f"Kart adı çakışması: {new['term']}")
                updates.append((row['id'], new))

        for word_id in removals:
            db.execute('DELETE FROM seen WHERE word_id=?', (word_id,))
            db.execute('DELETE FROM words WHERE id=?', (word_id,))
        for word_id, card in updates:
            db.execute(
                'UPDATE words SET normalized=?,term=?,meaning=?,explanation=?,example=?,translation=?,aliases=? WHERE id=?',
                (normalize(card['term']), card['term'], card['meaning'], card['explanation'],
                 card['example'], card['translation'], json.dumps(card['aliases'],ensure_ascii=False), word_id)
            )
        db.commit()
        print(f'{len(updates)} kart güncellendi; {len(removals)} kart aktif veritabanından arşive ayrıldı.')
        print('Korunan kartların kimlikleri, Biliyorum durumu ve tekrar geçmişi korundu.')
        print(f'Tam veritabanı yedeği: {backup}')
        print('Artık uygulamayı yeniden açabilirsin.')
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'Güncelleme yapılmadı: {error}', file=sys.stderr)
        sys.exit(1)
