import json
from pathlib import Path

import pandas as pd
import pytest

from labs.lab05 import analysis, parsing
from labs.lab05 import main as cli

VARIANT_12_DIR = Path(__file__).resolve().parents[1] / "data" / "variant_12"


def _make_html(cards_html: str, outside_html: str = "") -> str:
    return (
        "<!doctype html>"
        "<html><body>"
        f"{outside_html}"
        '<main id="measurements">'
        f"{cards_html}"
        "</main>"
        "</body></html>"
    )


def _card(
    record_id: str,
    observed_at: str,
    group: str,
    x: str,
    y: str,
) -> str:
    return (
        f'<article class="measurement" data-id="{record_id}">'
        "<h2>Observation <span>1</span></h2>"
        f'<time datetime="{observed_at}">Date: {observed_at}</time>'
        f'<span class="group">{group}</span>'
        f'<span class="x">{x}</span>'
        f'<span class="y">{y}</span>'
        "</article>"
    )


def test_parse_page_ignores_outside_elements():
    html = _make_html(
        cards_html=_card("V12-001", "2026-10-19", "group-1", "120", "18,5"),
        outside_html=(
            '<article class="measurement" data-id="OUTSIDE-1">'
            '<time datetime="2026-10-19">Date: 2026-10-19</time>'
            '<span class="group">group-1</span>'
            '<span class="x">999</span>'
            '<span class="y">999</span>'
            "</article>"
        ),
    )

    records = parsing.parse_page(html, "page_1.html")
    assert len(records) == 1
    assert records[0] == {
        "source_file": "page_1.html",
        "card_index": 1,
        "record_id": "V12-001",
        "observed_at": "2026-10-19",
        "group": "group-1",
        "x": "120",
        "y": "18,5",
    }


def test_parse_page_missing_container_raises():
    with pytest.raises(parsing.PageStructureError):
        parsing.parse_page(
            "<html><body><div>no container</div></body></html>", "page_1.html"
        )


def test_clean_decimal_comma_missing_y_and_invalid_y():
    raw_df = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "R-1",
                "observed_at": "2026-10-01",
                "group": "group-1",
                "x": " 45,5 ",
                "y": " 12,25 ",
            },
            {
                "source_file": "page_1.html",
                "card_index": 2,
                "record_id": "R-2",
                "observed_at": "2026-10-02",
                "group": "group-1",
                "x": "30",
                "y": "",
            },
            {
                "source_file": "page_1.html",
                "card_index": 3,
                "record_id": "R-3",
                "observed_at": "2026-10-03",
                "group": "group-1",
                "x": "25",
                "y": "abc",
            },
        ]
    )

    clean_df, rejected_df, quality = analysis.clean_dataframe(raw_df)

    assert len(clean_df) == 2
    assert clean_df.loc[0, "x"] == pytest.approx(45.5)
    assert clean_df.loc[0, "y"] == pytest.approx(12.25)
    assert pd.isna(clean_df.loc[1, "y"])

    assert len(rejected_df) == 1
    assert rejected_df.loc[0, "record_id"] == "R-3"
    assert rejected_df.loc[0, "reason"].strip() != ""

    assert quality["raw_count"] == 3
    assert quality["rejected_count"] == 1
    assert quality["duplicate_count"] == 0
    assert quality["clean_count"] == 2
    assert quality["missing_y_count"] == 1


def test_duplicate_record_id_keeps_first_and_counts_duplicate():
    raw_df = pd.DataFrame(
        [
            {
                "source_file": "page_1.html",
                "card_index": 1,
                "record_id": "DUP-1",
                "observed_at": "2026-10-01",
                "group": "group-1",
                "x": "10",
                "y": "20",
            },
            {
                "source_file": "page_2.html",
                "card_index": 4,
                "record_id": "DUP-1",
                "observed_at": "2026-10-05",
                "group": "group-2",
                "x": "99",
                "y": "80",
            },
        ]
    )

    clean_df, rejected_df, quality = analysis.clean_dataframe(raw_df)

    assert rejected_df.empty
    assert len(clean_df) == 1
    assert clean_df.loc[0, "source_file"] == "page_1.html"
    assert clean_df.loc[0, "card_index"] == 1
    assert clean_df.loc[0, "x"] == pytest.approx(10.0)
    assert clean_df.loc[0, "y"] == pytest.approx(20.0)
    assert quality["duplicate_count"] == 1
    assert quality["clean_count"] == 1


def test_reference_example_section_6_2():
    clean_df = pd.DataFrame(
        {
            "source_file": ["page_1.html", "page_1.html", "page_1.html"],
            "card_index": [1, 2, 3],
            "record_id": ["EX-1", "EX-2", "EX-3"],
            "observed_at": ["2026-10-01", "2026-10-01", "2026-10-01"],
            "group": ["group-1", "group-1", "group-1"],
            "x": [1.0, 2.0, 3.0],
            "y": [10.0, None, 30.0],
        }
    )
    threshold = 30.0

    group_summary = analysis.build_group_summary(clean_df, threshold)
    row = group_summary.iloc[0]
    assert row["group"] == "group-1"
    assert int(row["rows"]) == 3
    assert int(row["known_y"]) == 2
    assert int(row["missing_y"]) == 1
    assert float(row["mean_y"]) == pytest.approx(20.0)
    assert float(row["median_y"]) == pytest.approx(20.0)
    assert int(row["above_count"]) == 1

    numpy_summary = analysis.compute_numpy_summary(clean_df)
    assert numpy_summary["mean_y"] == pytest.approx(20.0)
    assert numpy_summary["std_y"] == pytest.approx(10.0)

    corr = analysis.compute_correlation_summary(clean_df)
    assert corr["overall"] == {"pairs": 2, "r": None, "status": "insufficient_data"}
    assert corr["by_group"]["group-1"] == {
        "pairs": 2,
        "r": None,
        "status": "insufficient_data",
    }


def test_negative_linear_correlation():
    clean_df = pd.DataFrame(
        {
            "source_file": ["page_1.html", "page_1.html", "page_1.html"],
            "card_index": [1, 2, 3],
            "record_id": ["L-1", "L-2", "L-3"],
            "observed_at": ["2026-10-01", "2026-10-02", "2026-10-03"],
            "group": ["group-1", "group-1", "group-1"],
            "x": [1.0, 2.0, 3.0],
            "y": [3.0, 2.0, 1.0],
        }
    )

    corr = analysis.compute_correlation_summary(clean_df)
    assert corr["overall"]["status"] == "ok"
    assert corr["overall"]["pairs"] == 3
    assert corr["overall"]["r"] == pytest.approx(-1.0)


def test_full_variant_12_pipeline(tmp_path, monkeypatch):
    if (
        not (VARIANT_12_DIR / "page_1.html").exists()
        or not (VARIANT_12_DIR / "page_2.html").exists()
    ):
        pytest.skip("Дані variant_12 відсутні у робочому каталозі.")

    monkeypatch.setattr(cli, "VARIANT_NUMBER", 12)
    out_dir = tmp_path / "run_01"

    exit_code = cli.main(
        ["--input-dir", str(VARIANT_12_DIR), "--output-dir", str(out_dir)]
    )
    assert exit_code == 0

    for filename in ("clean.csv", "rejected.csv", "group_summary.csv", "summary.json"):
        assert (out_dir / filename).is_file()

    summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["variant"] == 12
    assert summary["threshold"] == 35

    quality = summary["quality"]
    assert quality["raw_count"] == 40
    assert quality["rejected_count"] == 4
    assert quality["duplicate_count"] == 2
    assert quality["clean_count"] == 34
    assert quality["missing_y_count"] == 2

    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["by_group"]["group-4"]["status"] == "constant_input"

    group_summary = pd.read_csv(out_dir / "group_summary.csv")
    assert list(group_summary["rows"]) == [9, 9, 8, 8]
    assert list(group_summary["known_y"]) == [8, 8, 8, 8]
