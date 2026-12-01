import argparse
import sys
from pathlib import Path

import pandas as pd

from labs.lab05 import analysis, parsing
from shared.student import VARIANT_NUMBER

VARIANT_THRESHOLDS: dict[int, int] = {
    12: 35,
}


def _err(message: str) -> None:
    print(message, file=sys.stderr)


def _is_valid_int_variant(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _read_and_parse_pages(input_dir: Path) -> pd.DataFrame:
    if not input_dir.exists() or not input_dir.is_dir():
        raise FileNotFoundError(f"Каталог вхідних даних не існує: '{input_dir}'")

    records = []
    for filename in ("page_1.html", "page_2.html"):
        file_path = input_dir / filename
        if not file_path.exists() or not file_path.is_file():
            raise FileNotFoundError(f"Відсутній обов'язковий файл: '{file_path}'")
        html = file_path.read_text(encoding="utf-8")
        records.extend(parsing.parse_page(html, filename))

    return pd.DataFrame(records, columns=analysis.RAW_COLUMNS)


def _prepare_output_dir(output_dir: Path) -> None:
    if output_dir.exists():
        if not output_dir.is_dir():
            raise ValueError(
                f"Шлях '{output_dir}' існує, але не є каталогом (запис неможливий)."
            )
        if any(output_dir.iterdir()):
            raise ValueError(
                f"Цільовий каталог '{output_dir}' уже існує і не є порожнім; перезапис заборонено."
            )
    else:
        output_dir.mkdir(parents=True, exist_ok=True)


def _write_outputs(
    output_dir: Path,
    clean_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    group_summary_df: pd.DataFrame,
    summary_report: dict,
) -> None:
    clean_path = output_dir / "clean.csv"
    rejected_path = output_dir / "rejected.csv"
    group_summary_path = output_dir / "group_summary.csv"
    summary_path = output_dir / "summary.json"

    written: list[Path] = []
    try:
        clean_df.to_csv(clean_path, index=False, encoding="utf-8")
        written.append(clean_path)

        rejected_df.to_csv(rejected_path, index=False, encoding="utf-8")
        written.append(rejected_path)

        group_summary_df.to_csv(group_summary_path, index=False, encoding="utf-8")
        written.append(group_summary_path)

        analysis.write_summary_json(summary_path, summary_report)
        written.append(summary_path)
    except OSError as exc:
        raise OSError(
            f"Результат неповний: не вдалося записати вихідні файли до '{output_dir}' "
            f"(записано {len(written)} із 4: {', '.join(str(p) for p in written)})."
        ) from exc


def main(argv: list[str] | None = None) -> int:
    if not _is_valid_int_variant(VARIANT_NUMBER):
        _err("Помилка конфігурації: VARIANT_NUMBER має бути цілим числом.")
        return 2

    if VARIANT_NUMBER not in VARIANT_THRESHOLDS:
        _err(f"Помилка конфігурації: для варіанта {VARIANT_NUMBER} не задано поріг T.")
        return 2

    threshold = VARIANT_THRESHOLDS[VARIANT_NUMBER]

    parser = argparse.ArgumentParser(
        description="Обробка та аналіз даних спостережень (Варіант 12)"
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Каталог із файлами page_1.html та page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Новий або порожній каталог для збереження результатів",
    )
    args = parser.parse_args(argv)

    try:
        raw_df = _read_and_parse_pages(args.input_dir)
        clean_df, rejected_df, quality = analysis.clean_dataframe(raw_df)
        if quality["clean_count"] <= 0:
            raise analysis.DataQualityError(
                f"Після очищення не залишилось придатних рядків у '{args.input_dir}'."
            )
        group_summary_df = analysis.build_group_summary(clean_df, threshold)
        numpy_summary = analysis.compute_numpy_summary(clean_df)
        correlation = analysis.compute_correlation_summary(clean_df)
        summary_report = analysis.build_summary_report(
            variant=VARIANT_NUMBER,
            threshold=threshold,
            quality=quality,
            numpy_summary=numpy_summary,
            correlation=correlation,
        )
        _prepare_output_dir(args.output_dir)
        _write_outputs(
            output_dir=args.output_dir,
            clean_df=clean_df,
            rejected_df=rejected_df,
            group_summary_df=group_summary_df,
            summary_report=summary_report,
        )
    except UnicodeDecodeError as exc:
        _err(
            f"Помилка кодування (очікується UTF-8) у каталозі '{args.input_dir}': {exc.reason}"
        )
        return 1
    except OSError as exc:
        _err(f"Помилка введення-виведення ({args.output_dir}): {exc}")
        return 1
    except ValueError as exc:
        _err(f"Помилка обробки: {exc}")
        return 1

    print(f"Успішно сформовано звіт у каталозі '{args.output_dir}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
