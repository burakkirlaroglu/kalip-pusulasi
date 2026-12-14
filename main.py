"""PyCharm: select Python 3.11 or 3.12, install requirements, run this file."""
import sys

if __name__ == "__main__":
    try:
        from kalip_pusulasi.app import run
    except ModuleNotFoundError as exc:
        print(f"Eksik paket: {exc.name}\nPyCharm Terminal: python -m pip install -r requirements.txt")
        raise SystemExit(1) from exc
    sys.exit(run())
