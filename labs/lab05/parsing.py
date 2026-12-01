from pathlib import Path
from typing import Any

import pandas as pd
from bs4 import BeautifulSoup


class PageStructureError(ValueError):
    """Помилка структури HTML-сторінки (відсутній контейнер або картки)."""


def _attr_str(tag: Any, attr_name: str) -> str:
    if tag is None:
        return ""
    value = tag.get(attr_name)
    if value is None:     return ""
    if isinstance(value, list):
        return " ".join(str(v) for v in value).strip()
    return str(value).strip()


def _text_str(tag: Any) -> str:
    if tag is None:
        return ""
    return tag.get_text(" ", strip=True)


def parse_page(html: str, source_file: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")

    container = soup.select_one("main#measurements")
    if container is None:
        raise PageStructureError(
            f"У файлі '{source_file}' відсутній контейнер 'main#measurements'."
        )

    cards = container.select("article.measurement")
    if not cards:
        raise PageStructureError(
            f"У файлі '{source_file}' відсутні картки 'article.measurement' у контейнері."
        )

    records: list[dict[str, Any]] = []
    for card_index, card in enumerate(cards, start=1):
        time_el = card.select_one("time")
        group_el = card.select_one(".group")
        x_el = card.select_one(".x")
        y_el = card.select_one(".y")

        records.append(
            {
                "source_file": source_file,
                "card_index": card_index,
                "record_id": _attr_str(card, "data-id"),
                "observed_at": _attr_str(time_el, "datetime"),
                "group": _text_str(group_el),
                "x": _text_str(x_el),
                "y": _text_str(y_el),
            }
        )

    return records


def load_raw_dataframe(input_dir: Path | str) -> pd.DataFrame:
    base_dir = Path(input_dir)
    all_records: list[dict[str, Any]] = []

    for filename in ("page_1.html", "page_2.html"):
        file_path = base_dir / filename
        html = file_path.read_text(encoding="utf-8")
        all_records.extend(parse_page(html, filename))

    columns = [
        "source_file",
        "card_index",
        "record_id",
        "observed_at",
        "group",
        "x",
        "y",
    ]
    return pd.DataFrame(all_records, columns=columns)
