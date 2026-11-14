import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import requests

from labs.lab04 import analysis, api_client
from shared.student import VARIANT_NUMBER

CVE_RE = re.compile(r"CVE-[0-9]{4}-[0-9]{4,}")


def _err(message: str) -> None:
    print(message, file=sys.stderr)


def load_response(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _valid_variant(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 15


def main(argv: list[str] | None = None) -> int:
    if not _valid_variant(VARIANT_NUMBER):
        _err("Помилка: VARIANT_NUMBER має бути цілим числом від 1 до 15.")
        return 2

    parser = argparse.ArgumentParser(description="Перегляд CVE через NVD API")
    parser.add_argument("--cve", required=True, help="Ідентифікатор CVE-YYYY-NNNN")
    parser.add_argument("--input", type=Path, help="Локальна відповідь NVD (JSON)")
    args = parser.parse_args(argv)

    if not CVE_RE.fullmatch(args.cve):
        _err("Помилка: ідентифікатор має формат CVE-YYYY-NNNN (4+ цифри).")
        return 2

    try:
        if args.input is not None:
            payload = load_response(args.input)
        else:
            payload = api_client.fetch_response(args.cve)
    except requests.exceptions.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        _err(f"Помилка: сервіс повернув HTTP-статус {code}.")
        return 1
    except api_client.UnexpectedStatusError as exc:
        _err(f"Помилка: неочікуваний HTTP-статус {exc.status_code}.")
        return 1
    except requests.exceptions.Timeout:
        _err("Помилка: перевищено час очікування відповіді.")
        return 1
    except requests.exceptions.ConnectionError:
        _err("Помилка: не вдалося встановити з'єднання з сервісом.")
        return 1
    except requests.exceptions.JSONDecodeError:
        _err("Помилка: відповідь сервісу не є коректним JSON.")
        return 1
    except requests.exceptions.RequestException:
        _err("Помилка: не вдалося виконати запит.")
        return 1
    except OSError:
        _err("Помилка: не вдалося прочитати файл.")
        return 1
    except ValueError:
        _err("Помилка: файл не містить коректного UTF-8 JSON.")
        return 1

    try:
        record = analysis.extract_record(payload, args.cve)
        report = analysis.build_report(record, args.cve, VARIANT_NUMBER)
    except ValueError as exc:
        _err(f"Помилка даних: {exc}")
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
