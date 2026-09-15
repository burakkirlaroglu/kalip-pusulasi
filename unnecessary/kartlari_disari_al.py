import json
import os
import sqlite3
import sys

from datetime import datetime
from pathlib import Path


def database_path():
    if sys.platform == "darwin":
        folder = (
            Path.home()
            / "Library"
            / "Application Support"
            / "KalipPusulasi"
        )
    else:
        folder = (
            Path(
                os.environ.get(
                    "XDG_DATA_HOME",
                    str(Path.home() / ".local" / "share"),
                )
            )
            / "KalipPusulasi"
        )

    return folder / "words.sqlite3"


def main():
    # İstersen veritabanı yolunu terminalden verebilirsin.
    path = (
        Path(sys.argv[1]).expanduser().resolve()
        if len(sys.argv) > 1
        else database_path().resolve()
    )

    if not path.is_file():
        raise FileNotFoundError(
            f"Kart veritabanı bulunamadı:\n{path}"
        )

    # Salt okunur: veritabanına yazma yapılmaz.
    connection = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True,
    )
    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute(
            """
            SELECT
                id, term, meaning, explanation,
                example, translation, aliases, known
            FROM words
            ORDER BY id
            """
        ).fetchall()
    finally:
        connection.close()

    cards = []

    for row in rows:
        card = dict(row)
        card["aliases"] = json.loads(card["aliases"] or "[]")
        card["known"] = bool(card["known"])
        cards.append(card)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output = (
        Path(__file__).resolve().parent
        / f"tum_kartlar_{timestamp}.json"
    )

    with output.open("x", encoding="utf-8") as file:
        json.dump(
            cards,
            file,
            ensure_ascii=False,
            indent=2,
        )
        file.write("\n")

    print(f"{len(cards)} kart dışarı aktarıldı.")
    print(f"JSON dosyası:\n{output}")
    print("\nBu JSON dosyasını sohbete yükleyebilirsin.")


if __name__ == "__main__":
    main()