CVE = "CVE-2099-10001"
VECTOR = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:L"


def make_metric(score, conf="LOW", *, type_="Primary", source="nvd@nist.gov"):
    return {
        "source": source,
        "type": type_,
        "cvssData": {
            "version": "3.1",
            "vectorString": VECTOR,
            "baseScore": score,
            "attackVector": "NETWORK",
            "attackComplexity": "LOW",
            "privilegesRequired": "NONE",
            "userInteraction": "NONE",
            "scope": "UNCHANGED",
            "confidentialityImpact": conf,
            "integrityImpact": "LOW",
            "availabilityImpact": "LOW",
        },
    }


def make_payload(*metrics, status="Analyzed"):
    cve = {
        "id": CVE,
        "descriptions": [
            {"lang": "es", "value": "Hola"},
            {"lang": "en", "value": "Test"},
        ],
    }
    if status is not None:
        cve["vulnStatus"] = status
    if metrics:
        cve["metrics"] = {"cvssMetricV31": list(metrics)}
    return {"vulnerabilities": [{"cve": cve}]}
