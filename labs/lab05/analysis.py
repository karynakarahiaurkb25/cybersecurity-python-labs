import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import pearsonr

ALLOWED_GROUPS: set[str] = {"group-1", "group-2", "group-3", "group-4"}
MISSING_Y_TOKENS: set[str] = {"", "—", "–", "-"}
RAW_COLUMNS: list[str] = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
REJECTED_COLUMNS: list[str] = [*RAW_COLUMNS, "reason"]
CLEAN_COLUMNS: list[str] = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
GROUP_SUMMARY_COLUMNS: list[str] = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


class DataQualityError(ValueError):
    """Помилка якості або узгодженості даних після очищення."""


class CalculationError(ValueError):
    """Помилка чисельних обчислень або некоректних статистичних результатів."""


def _parse_observed_at(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        raise TypeError("observed_at має бути рядком у форматі YYYY-MM-DD")
    text = raw_value.strip()
    if not text:
        raise ValueError("відсутнє значення observed_at")
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"некоректна дата observed_at '{text}'") from exc
    return parsed.isoformat()


def _parse_non_negative_float(raw_value: Any, field_name: str) -> float:
    if raw_value is None or (isinstance(raw_value, float) and np.isnan(raw_value)):
        raise ValueError(f"відсутнє значення {field_name}")
    if isinstance(raw_value, bool):
        raise TypeError(f"некоректне числове значення {field_name}")
    if isinstance(raw_value, (int, float)):
        num = float(raw_value)
    elif isinstance(raw_value, str):
        cleaned = raw_value.strip().replace(",", ".")
        if not cleaned:
            raise ValueError(f"порожнє значення {field_name}")
        try:
            num = float(cleaned)
        except ValueError as exc:
            raise ValueError(f"некоректне число {field_name}: '{raw_value}'") from exc
    else:
        raise TypeError(f"непідтримуваний тип {field_name}")

    if not np.isfinite(num) or num < 0.0:
        raise ValueError(f"неприпустиме числове значення {field_name}: {num}")
    return num


def _parse_optional_y(raw_value: Any) -> float | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, float):
        if np.isnan(raw_value):
            return None
        if not np.isfinite(raw_value) or raw_value < 0.0:
            raise ValueError(f"неприпустиме числове значення y: {raw_value}")
        return float(raw_value)
    if isinstance(raw_value, bool):
        raise TypeError("некоректне значення y")
    if isinstance(raw_value, (int, float)):
        num = float(raw_value)
        if not np.isfinite(num) or num < 0.0:
            raise ValueError(f"неприпустиме числове значення y: {num}")
        return num
    if isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if cleaned in MISSING_Y_TOKENS:
            return None
        normalized = cleaned.replace(",", ".")
        try:
            num = float(normalized)
        except ValueError as exc:
            raise ValueError(f"некоректне числове значення y: '{raw_value}'") from exc
        if not np.isfinite(num) or num < 0.0:
            raise ValueError(f"неприпустиме числове значення y: {num}")
        return num
    raise TypeError("непідтримуваний тип y")


def clean_dataframe(
    raw_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    raw_count = len(raw_df)
    valid_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for _, row in raw_df.iterrows():
        raw_record: dict[str, Any] = {
            "source_file": (
                "" if pd.isna(row.get("source_file")) else str(row.get("source_file"))
            ),
            "card_index": row.get("card_index"),
            "record_id": (
                "" if pd.isna(row.get("record_id")) else str(row.get("record_id"))
            ),
            "observed_at": (
                "" if pd.isna(row.get("observed_at")) else str(row.get("observed_at"))
            ),
            "group": "" if pd.isna(row.get("group")) else str(row.get("group")),
            "x": "" if pd.isna(row.get("x")) else str(row.get("x")),
            "y": "" if pd.isna(row.get("y")) else str(row.get("y")),
        }

        reasons: list[str] = []

        record_id = raw_record["record_id"].strip()
        if not record_id:
            reasons.append("порожній або відсутній record_id")

        observed_at: str | None = None
        try:
            observed_at = _parse_observed_at(raw_record["observed_at"])
        except (TypeError, ValueError) as exc:
            reasons.append(str(exc))

        group_val = raw_record["group"].strip()
        if group_val not in ALLOWED_GROUPS:
            reasons.append(f"недопустима група '{group_val}'")

        x_val: float | None = None
        try:
            x_val = _parse_non_negative_float(raw_record["x"], "x")
        except (TypeError, ValueError) as exc:
            reasons.append(str(exc))

        y_val: float | None = None
        try:
            y_val = _parse_optional_y(raw_record["y"])
        except (TypeError, ValueError) as exc:
            reasons.append(str(exc))

        if reasons:
            rejected_rows.append({**raw_record, "reason": "; ".join(reasons)})
            continue

        valid_rows.append(
            {
                "source_file": raw_record["source_file"],
                "card_index": int(raw_record["card_index"]),
                "record_id": record_id,
                "observed_at": observed_at,
                "group": group_val,
                "x": x_val,
                "y": y_val,
            }
        )

    rejected_df = pd.DataFrame(rejected_rows, columns=REJECTED_COLUMNS)

    if valid_rows:
        valid_df = pd.DataFrame(valid_rows, columns=CLEAN_COLUMNS)
        before_dedup = len(valid_df)
        clean_df = valid_df.drop_duplicates(
            subset=["record_id"], keep="first"
        ).reset_index(drop=True)
        duplicate_count = before_dedup - len(clean_df)
        clean_df["x"] = pd.to_numeric(clean_df["x"], errors="raise").astype(float)
        clean_df["y"] = pd.to_numeric(clean_df["y"], errors="raise").astype(float)
        clean_df["observed_at"] = clean_df["observed_at"].astype(str)
    else:
        clean_df = pd.DataFrame(
            {
                "source_file": pd.Series(dtype="str"),
                "card_index": pd.Series(dtype="int64"),
                "record_id": pd.Series(dtype="str"),
                "observed_at": pd.Series(dtype="str"),
                "group": pd.Series(dtype="str"),
                "x": pd.Series(dtype="float64"),
                "y": pd.Series(dtype="float64"),
            }
        )
        duplicate_count = 0

    rejected_count = len(rejected_df)
    clean_count = len(clean_df)
    missing_y_count = int(clean_df["y"].isna().sum())

    if raw_count != rejected_count + duplicate_count + clean_count:
        raise DataQualityError(
            "Порушено інваріант кількості записів: "
            f"{raw_count} != {rejected_count} + {duplicate_count} + {clean_count}"
        )

    quality = {
        "raw_count": raw_count,
        "rejected_count": rejected_count,
        "duplicate_count": duplicate_count,
        "clean_count": clean_count,
        "missing_y_count": missing_y_count,
    }
    return clean_df, rejected_df, quality


def build_group_summary(clean_df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    if clean_df.empty:
        return pd.DataFrame(columns=GROUP_SUMMARY_COLUMNS)

    summary_rows: list[dict[str, Any]] = []
    for group_name in sorted(clean_df["group"].unique()):
        grp = clean_df[clean_df["group"] == group_name]
        rows_count = len(grp)
        known_series = grp["y"].dropna()
        known_count = len(known_series)
        missing_count = int(grp["y"].isna().sum())

        if known_count > 0:
            known_arr = known_series.to_numpy(dtype=float)
            mean_val: float | None = float(np.mean(known_arr))
            median_val: float | None = float(np.median(known_arr))
            above_count = int(np.sum(known_arr >= threshold))
        else:
            mean_val = None
            median_val = None
            above_count = 0

        summary_rows.append(
            {
                "group": str(group_name),
                "rows": rows_count,
                "known_y": known_count,
                "missing_y": missing_count,
                "mean_y": mean_val,
                "median_y": median_val,
                "above_count": above_count,
            }
        )

    return pd.DataFrame(summary_rows, columns=GROUP_SUMMARY_COLUMNS)


def compute_numpy_summary(clean_df: pd.DataFrame) -> dict[str, float | None]:
    known_series = clean_df["y"].dropna()
    if known_series.empty:
        return {"mean_y": None, "std_y": None}

    values = known_series.to_numpy(dtype=float)
    if values.size == 0 or not np.all(np.isfinite(values)):
        raise CalculationError(
            "Масив відомих значень y містить некоректні або нескінченні числа."
        )

    mean_val = float(np.mean(values))
    std_val = float(np.std(values, ddof=0))

    if not np.isfinite(mean_val) or not np.isfinite(std_val):
        raise CalculationError(
            "Обчислені показники mean_y або std_y не є скінченними числами."
        )

    return {"mean_y": mean_val, "std_y": std_val}


def _pearson_for_pairs(x_vals: np.ndarray, y_vals: np.ndarray) -> dict[str, Any]:
    pairs = len(x_vals)
    if pairs < 3:
        return {"pairs": pairs, "r": None, "status": "insufficient_data"}

    if np.ptp(x_vals) == 0.0 or np.ptp(y_vals) == 0.0:
        return {"pairs": pairs, "r": None, "status": "constant_input"}

    stat = float(pearsonr(x_vals, y_vals).statistic)
    if not np.isfinite(stat):
        raise CalculationError(
            "Коефіцієнт кореляції Пірсона повернув невизначене або нескінченне значення."
        )

    return {"pairs": pairs, "r": stat, "status": "ok"}


def compute_correlation_summary(clean_df: pd.DataFrame) -> dict[str, Any]:
    valid_mask = clean_df["x"].notna() & clean_df["y"].notna()
    overall_df = clean_df.loc[valid_mask]
    overall = _pearson_for_pairs(
        overall_df["x"].to_numpy(dtype=float),
        overall_df["y"].to_numpy(dtype=float),
    )

    by_group: dict[str, dict[str, Any]] = {}
    groups = sorted(clean_df["group"].dropna().unique())
    for group_name in groups:
        grp_valid = clean_df[(clean_df["group"] == group_name) & valid_mask]
        by_group[str(group_name)] = _pearson_for_pairs(
            grp_valid["x"].to_numpy(dtype=float),
            grp_valid["y"].to_numpy(dtype=float),
        )

    return {"overall": overall, "by_group": by_group}


def build_summary_report(
    variant: int,
    threshold: float,
    quality: dict[str, int],
    numpy_summary: dict[str, float | None],
    correlation: dict[str, Any],
) -> dict[str, Any]:
    clean_quality = {k: int(v) for k, v in quality.items()}
    clean_numpy = {
        "mean_y": (
            None if numpy_summary["mean_y"] is None else float(numpy_summary["mean_y"])
        ),
        "std_y": (
            None if numpy_summary["std_y"] is None else float(numpy_summary["std_y"])
        ),
    }

    overall = correlation["overall"]
    clean_overall = {
        "pairs": int(overall["pairs"]),
        "r": None if overall["r"] is None else float(overall["r"]),
        "status": str(overall["status"]),
    }

    clean_by_group: dict[str, dict[str, Any]] = {}
    for grp_name, stats in correlation["by_group"].items():
        clean_by_group[str(grp_name)] = {
            "pairs": int(stats["pairs"]),
            "r": None if stats["r"] is None else float(stats["r"]),
            "status": str(stats["status"]),
        }

    return {
        "variant": int(variant),
        "threshold": (
            int(threshold) if float(threshold).is_integer() else float(threshold)
        ),
        "quality": clean_quality,
        "numpy_summary": clean_numpy,
        "correlation": {
            "overall": clean_overall,
            "by_group": clean_by_group,
        },
    }


def write_summary_json(path: Path | str, report: dict[str, Any]) -> None:
    target = Path(path)
    target.write_text(
        json.dumps(report, allow_nan=False, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )