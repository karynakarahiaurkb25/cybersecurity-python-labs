import math
from typing import Any


class DataError(ValueError):
    """Порушення контракту даних NVD (структура, типи, значення)."""


RULES: dict[int, tuple[float, str, str]] = {
    1: (7.0, "attackVector", "NETWORK"),
    2: (8.0, "attackComplexity", "LOW"),
    3: (7.0, "privilegesRequired", "NONE"),
    4: (8.0, "userInteraction", "NONE"),
    5: (7.0, "confidentialityImpact", "HIGH"),
    6: (7.0, "integrityImpact", "HIGH"),
    7: (7.0, "availabilityImpact", "HIGH"),
    8: (9.0, "scope", "CHANGED"),
    9: (5.0, "attackVector", "LOCAL"),
    10: (6.0, "privilegesRequired", "LOW"),
    11: (6.0, "userInteraction", "REQUIRED"),
    12: (6.0, "confidentialityImpact", "LOW"),
    13: (6.0, "integrityImpact", "LOW"),
    14: (6.0, "availabilityImpact", "LOW"),
    15: (8.0, "attackComplexity", "HIGH"),
}

ALLOWED: dict[str, tuple[str, ...]] = {
    "attackVector": ("NETWORK", "ADJACENT_NETWORK", "LOCAL", "PHYSICAL"),
    "attackComplexity": ("LOW", "HIGH"),
    "privilegesRequired": ("NONE", "LOW", "HIGH"),
    "userInteraction": ("NONE", "REQUIRED"),
    "scope": ("UNCHANGED", "CHANGED"),
    "confidentialityImpact": ("NONE", "LOW", "HIGH"),
    "integrityImpact": ("NONE", "LOW", "HIGH"),
    "availabilityImpact": ("NONE", "LOW", "HIGH"),
}


def _optional_str(container: dict[str, Any], key: str) -> str | None:
    if key not in container:
        return None
    value = container[key]
    if not isinstance(value, str) or not value.strip():
        raise DataError(f"Поле {key} має бути непорожнім рядком")
    return value


def _english_description(cve: dict[str, Any]) -> str | None:
    if "descriptions" not in cve:
        return None
    items = cve["descriptions"]
    if not isinstance(items, list):
        raise DataError("descriptions має бути списком")
    chosen = None
    for item in items:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("lang"), str)
            or not isinstance(item.get("value"), str)
        ):
            raise DataError("Елемент descriptions має містити рядки lang і value")
        if chosen is None and item["lang"] == "en" and item["value"].strip():
            chosen = item["value"]
    return chosen


def _validate_score(score: Any) -> float:
    if (
        isinstance(score, bool)
        or not isinstance(score, (int, float))
        or not math.isfinite(score)
        or not 0 <= score <= 10
    ):
        raise DataError("baseScore має бути скінченним числом від 0 до 10")
    return score


def extract_record(payload: Any, cve_id: str) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        raise DataError("Відповідь має бути JSON-об'єктом")
    vulns = payload.get("vulnerabilities")
    if not isinstance(vulns, list):
        raise DataError("Поле vulnerabilities має бути списком")
    if not vulns:
        return None
    if len(vulns) > 1:
        raise DataError("Очікувано не більше одного запису")
    item = vulns[0]
    if not isinstance(item, dict) or not isinstance(item.get("cve"), dict):
        raise DataError("Елемент vulnerabilities має містити об'єкт cve")
    cve = item["cve"]
    if cve.get("id") != cve_id:
        raise DataError("cve.id не збігається із запитаним")

    status = _optional_str(cve, "vulnStatus")
    record: dict[str, Any] = {
        "cve_id": cve_id,
        "vuln_status": status,
        "description": _english_description(cve),
        "score": None,
        "score_source": None,
        "cvss_version": None,
        "vector": None,
        "cvss_data": None,
    }
    if status is None or status == "Rejected":
        return record

    if "metrics" not in cve:
        return record
    metrics = cve["metrics"]
    if not isinstance(metrics, dict):
        raise DataError("metrics має бути об'єктом")
    if "cvssMetricV31" not in metrics:
        return record
    entries = metrics["cvssMetricV31"]
    if not isinstance(entries, list):
        raise DataError("cvssMetricV31 має бути списком")
    if not entries:
        return record
    if not all(isinstance(e, dict) for e in entries):
        raise DataError("Елементи cvssMetricV31 мають бути об'єктами")

    chosen = next((e for e in entries if e.get("type") == "Primary"), entries[0])
    cvss = chosen.get("cvssData")
    if not isinstance(cvss, dict):
        raise DataError("cvssData має бути об'єктом")
    record["score"] = _validate_score(cvss.get("baseScore"))
    version = _optional_str(cvss, "version")
    if version is not None and version != "3.1":
        raise DataError("cvssData.version має дорівнювати 3.1")
    record["cvss_version"] = version
    record["vector"] = _optional_str(cvss, "vectorString")
    record["score_source"] = _optional_str(chosen, "source")
    record["cvss_data"] = dict(cvss)
    return record


def build_report(
    record: dict[str, Any] | None, cve_id: str, variant: int
) -> dict[str, Any]:
    """Застосовує правило варіанта й повертає словник звіту."""
    if variant not in RULES:
        raise DataError("Невідомий номер варіанта")
    threshold, field, expected = RULES[variant]
    report: dict[str, Any] = {
        "cve_id": cve_id,
        "variant": variant,
        "description": None,
        "vuln_status": None,
        "cvss_version": None,
        "score": None,
        "score_source": None,
        "vector": None,
        "rule": {"threshold": threshold, "field": field, "expected": expected},
        "observed": None,
        "decision": "not_found",
    }
    if record is None:
        return report

    report["description"] = record["description"]
    report["vuln_status"] = record["vuln_status"]
    if record["vuln_status"] == "Rejected":
        report["decision"] = "rejected"
        return report
    if record["vuln_status"] is None:
        report["decision"] = "insufficient_data"
        return report
    if record["score"] is None:
        report["decision"] = "insufficient_data"
        return report

    report["cvss_version"] = record["cvss_version"]
    report["score"] = record["score"]
    report["score_source"] = record["score_source"]
    report["vector"] = record["vector"]

    cvss_data = record["cvss_data"]
    if field not in cvss_data:
        report["decision"] = "insufficient_data"
        return report
    observed = cvss_data[field]
    if not isinstance(observed, str) or observed not in ALLOWED[field]:
        raise DataError(f"Недопустиме значення поля {field}")
    report["observed"] = observed
    if record["score"] >= threshold and observed == expected:
        report["decision"] = "review"
    else:
        report["decision"] = "other"
    return report
