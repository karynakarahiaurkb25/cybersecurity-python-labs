import copy

import pytest

from labs.lab04.analysis import build_report, extract_record
from labs.lab04.tests.helpers import CVE, make_metric, make_payload

V = 12


def run(payload):
    return build_report(extract_record(payload, CVE), CVE, V)


@pytest.mark.parametrize(
    "score, conf, expected",
    [
        (5.9, "LOW", "other"),  # нижче порога
        (6.0, "LOW", "review"),  # на порозі
        (6.1, "LOW", "review"),  # вище порога
        (9.8, "HIGH", "other"),  # висока оцінка, ознака не та
        (9.8, "NONE", "other"),
        (5.9, "HIGH", "other"),
    ],
)
def test_decision(score, conf, expected):
    report = run(make_payload(make_metric(score, conf)))
    assert report["decision"] == expected
    assert report["observed"] == conf
    assert report["rule"] == {
        "threshold": 6.0,
        "field": "confidentialityImpact",
        "expected": "LOW",
    }


def test_not_found():
    report = run({"vulnerabilities": []})
    assert report["decision"] == "not_found"
    assert report["cve_id"] == CVE and report["variant"] == 12
    assert report["score"] is None and report["description"] is None


def test_rejected_ignores_high_score():
    report = run(make_payload(make_metric(9.0), status="Rejected"))
    assert report["decision"] == "rejected"
    assert report["score"] is None and report["observed"] is None
    assert report["vuln_status"] == "Rejected"
    assert report["description"] == "Test"


def test_missing_status():
    report = run(make_payload(make_metric(9.0), status=None))
    assert report["decision"] == "insufficient_data"
    assert report["vuln_status"] is None


def test_missing_metrics():
    assert run(make_payload())["decision"] == "insufficient_data"


def test_empty_metrics_list():
    payload = make_payload()
    payload["vulnerabilities"][0]["cve"]["metrics"] = {"cvssMetricV31": []}
    assert run(payload)["decision"] == "insufficient_data"


def test_missing_required_field():
    metric = make_metric(7.0)
    del metric["cvssData"]["confidentialityImpact"]
    report = run(make_payload(metric))
    assert report["decision"] == "insufficient_data"
    assert report["score"] == 7.0 and report["observed"] is None


@pytest.mark.parametrize("bad", [None, "SEVERE", 5, ["LOW"]])
def test_bad_field_value_raises(bad):
    with pytest.raises(ValueError):
        run(make_payload(make_metric(7.0, bad)))


@pytest.mark.parametrize(
    "bad_score", ["9.8", True, None, float("nan"), float("inf"), -0.1, 10.1]
)
def test_bad_score_raises(bad_score):
    with pytest.raises(ValueError):
        run(make_payload(make_metric(bad_score)))


def test_primary_beats_earlier_secondary():
    payload = make_payload(
        make_metric(3.0, "HIGH", type_="Secondary", source="other"),
        make_metric(7.0, "LOW", type_="Primary", source="nvd@nist.gov"),
    )
    report = run(payload)
    assert (report["score"], report["score_source"], report["decision"]) == (
        7.0,
        "nvd@nist.gov",
        "review",
    )


def test_first_when_no_primary():
    payload = make_payload(
        make_metric(7.0, "LOW", type_="Secondary", source="a"),
        make_metric(2.0, "HIGH", type_="Secondary", source="b"),
    )
    report = run(payload)
    assert report["score_source"] == "a" and report["decision"] == "review"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(vulnerabilities="x"),
        lambda p: p["vulnerabilities"][0]["cve"].update(id="CVE-2099-99999"),
        lambda p: p["vulnerabilities"].append(copy.deepcopy(p["vulnerabilities"][0])),
        lambda p: p["vulnerabilities"][0]["cve"].update(metrics=None),
        lambda p: p["vulnerabilities"][0]["cve"].update(vulnStatus=""),
    ],
)
def test_structure_errors(mutate):
    payload = make_payload(make_metric(7.0))
    mutate(payload)
    with pytest.raises(ValueError):
        extract_record(payload, CVE)


def test_payload_not_mutated():
    payload = make_payload(make_metric(7.0))
    snapshot = copy.deepcopy(payload)
    run(payload)
    assert payload == snapshot


def test_not_dict_payload():
    with pytest.raises(ValueError):
        extract_record([], CVE)
