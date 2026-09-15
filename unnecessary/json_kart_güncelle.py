"""Uygulama kapalıyken çalıştır: python json_kart_guncelle.py"""
import ast
import shutil
import textwrap

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_PATH = ROOT / "kalip_pusulasi" / "app.py"
MARKER = "# JSON_CARD_EDITOR_V1"


ADD_WORDS = '''
def add_words(self):
    import json

    try:
        raw = self.bulk.toPlainText().strip()

        if not raw:
            raise ValueError("Önce JSON biçiminde kart ekle.")

        if len(raw.encode("utf-8")) > 10_000_000:
            raise ValueError("JSON metni 10 MB'den küçük olmalı.")

        # Sohbetten kopyalanan ```json bloklarını da kabul et.
        lines = raw.splitlines()
        if (
            len(lines) >= 3
            and lines[0].strip().lower() in ("```", "```json")
            and lines[-1].strip() == "```"
        ):
            raw = "\\n".join(lines[1:-1])

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"JSON hatası: {error.lineno}. satır, "
                f"{error.colno}. sütun.\\n"
                f"{error.msg}\\n\\n"
                "Çift tırnakları ve virgülleri kontrol et."
            ) from error

        # Tek kart, kart listesi veya mevcut dışa aktarma biçimi.
        if isinstance(payload, dict) and "words" in payload:
            items = payload["words"]
        elif isinstance(payload, dict):
            items = [payload]
        else:
            items = payload

        if not isinstance(items, list):
            raise ValueError(
                "Tek kart için JSON nesnesi, çoklu kart için JSON listesi kullan."
            )

        if not 1 <= len(items) <= 5000:
            raise ValueError("Bir seferde 1–5000 kart ekleyebilirsin.")

        existing = {
            normalize(word.term): word
            for word in self.store.words()
        }

        fields = (
            "term", "meaning", "explanation",
            "example", "translation", "aliases", "known",
        )
        allowed = set(fields) | {"id"}
        seen = set()
        prepared = []
        added = 0
        updated = 0

        # Önce bütün kartları doğrula; sonra tek işlemde kaydet.
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"{index}. kart bir JSON nesnesi olmalı.")

            unknown = set(item) - allowed
            if unknown:
                raise ValueError(
                    f"{index}. kartta tanınmayan alanlar: "
                    + ", ".join(sorted(unknown))
                )

            term = item.get("term")
            if not isinstance(term, str) or not normalize(term):
                raise ValueError(
                    f"{index}. kartta geçerli bir term alanı gerekli."
                )

            key = normalize(term)
            if key in seen:
                raise ValueError(
                    f"Aynı listede '{term}' birden fazla kez yazılmış."
                )
            seen.add(key)

            if "known" in item and not isinstance(item["known"], bool):
                raise ValueError(
                    f"{term}: known alanı true veya false olmalı."
                )

            old = existing.get(key)
            if old is not None:
                data = {
                    field: getattr(old, field)
                    for field in fields
                }
                updated += 1
            else:
                data = {}
                added += 1

            # Gönderilmeyen alanlar mevcut kartta korunur.
            # Açıkça gönderilen "" veya [] ise alanı temizler.
            for field in fields:
                if field in item:
                    data[field] = item[field]

            # JSON'daki id yerel veritabanı kimliğini değiştirmez.
            try:
                prepared.append(Word.from_dict(data))
            except ValueError as error:
                raise ValueError(f"{index}. kart: {error}") from error

        self.store.upsert(prepared, merge=False)
        self.bulk.clear()
        self.refresh_words()
        self.word_status.setText(
            f"{added} yeni kart eklendi, {updated} kart güncellendi."
        )

    except Exception as error:
        self.warning(str(error))
'''


EDIT_SELECTED = '''
def edit_selected(self):
    import json

    word = self.selected_word()
    if word is None:
        return

    payload = {
        "term": word.term,
        "meaning": word.meaning,
        "explanation": word.explanation,
        "example": word.example,
        "translation": word.translation,
        "aliases": word.aliases,
    }

    self.bulk.setPlainText(
        json.dumps(payload, ensure_ascii=False, indent=2)
    )
    self.bulk.setFocus()
    self.word_status.setText(
        "JSON'u düzenleyip Kaydet'e bas. "
        "Gönderilmeyen alanlar korunur; boş değerler alanı temizler."
    )
'''


EXAMPLE = [
    {
        "term": "give it a try",
        "meaning": "bir denemek / şans vermek",
        "explanation": "Sonuçtan emin olmasan da denemeyi önerir.",
        "example": "I'm not sure, but I'll give it a try.",
        "translation": "Emin değilim ama bir deneyeceğim.",
        "aliases": ["gave it a try", "giving it a try"],
    }
]


def main():
    import json

    if not APP_PATH.is_file():
        raise ValueError(f"app.py bulunamadı: {APP_PATH}")

    source = APP_PATH.read_text(encoding="utf-8")
    if MARKER in source:
        print("JSON kart editörü zaten kurulmuş.")
        return

    tree = ast.parse(source)
    window = next(
        (
            node for node in tree.body
            if isinstance(node, ast.ClassDef)
            and node.name == "MainWindow"
        ),
        None,
    )
    if window is None:
        raise ValueError("MainWindow sınıfı bulunamadı.")

    methods = {
        node.name: node
        for node in window.body
        if isinstance(node, ast.FunctionDef)
    }

    for name in ("build_vocabulary", "add_words", "edit_selected"):
        if name not in methods:
            raise ValueError(f"MainWindow.{name} bulunamadı.")

    lines = source.splitlines(keepends=True)
    edits = []

    for name, replacement in (
        ("add_words", ADD_WORDS),
        ("edit_selected", EDIT_SELECTED),
    ):
        node = methods[name]
        start = min(
            [node.lineno]
            + [decorator.lineno for decorator in node.decorator_list]
        ) - 1

        code = textwrap.indent(
            textwrap.dedent(replacement).strip(),
            "    ",
        ) + "\n"

        edits.append((start, node.end_lineno, code))

    # build_vocabulary'nin mevcut arayüzünü koru,
    # dönüşünden hemen önce JSON editörüne dönüştür.
    builder = methods["build_vocabulary"]
    return_node = builder.body[-1]
    if not isinstance(return_node, ast.Return):
        raise ValueError("build_vocabulary yapısı beklenen biçimde değil.")

    placeholder = json.dumps(EXAMPLE, ensure_ascii=False, indent=2)

    configuration = f'''
self.bulk.setPlaceholderText({placeholder!r})
self.bulk.setMinimumHeight(190)
self.bulk.setMaximumHeight(320)

for widget in page.findChildren(QLabel):
    if widget.text().startswith("Her satıra:"):
        widget.setText(
            "JSON yapıştır: tek kart için {{...}}, "
            "çoklu kart için [{{...}}, {{...}}]."
        )

for widget in page.findChildren(QPushButton):
    if widget.text() == "Ekle / dolu alanları güncelle":
        widget.setText("JSON kartlarını kaydet")

self.word_status.setText(
    "1–5000 kart ekleyebilirsin. Aynı term güncellenir. "
    "Gönderilmeyen alanlar ve Biliyorum durumu korunur."
)
'''
    edits.append(
        (
            return_node.lineno - 1,
            return_node.lineno - 1,
            textwrap.indent(
                textwrap.dedent(configuration).strip(),
                "        ",
            ) + "\n",
        )
    )

    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement]

    output = "".join(lines) + "\n" + MARKER + "\n"
    compile(output, str(APP_PATH), "exec")

    backup = APP_PATH.with_name(
        "app_json_oncesi_"
        + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        + ".py.bak"
    )
    shutil.copy2(APP_PATH, backup)

    temporary = APP_PATH.with_name("app.py.json-update.tmp")
    temporary.write_text(output, encoding="utf-8")
    temporary.replace(APP_PATH)

    print("JSON kart editörü eklendi.")
    print(f"Kod yedeği: {backup}")
    print("main_guncel.py ile uygulamayı yeniden aç.")
    print("Kelimelerim → JSON yapıştır → JSON kartlarını kaydet")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Güncelleme tamamlanamadı: {error}")
        raise SystemExit(1)