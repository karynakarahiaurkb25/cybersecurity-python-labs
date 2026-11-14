import json
from pathlib import Path

import pytest
import requests

from labs.lab04 import api_client
from labs.lab04 import main as cli
from labs.lab04.tests.helpers import CVE, make_metric, make_payload

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "nvd_sample.json"


@pytest.fixture(autouse=True)
def variant_12(monkeypatch):
    monkeypatch.setattr(cli, "VARIANT_NUMBER", 12)


@pytest.fixture
def no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("мережевий виклик у локальному режимі")

    monkeypatch.setattr(api_client, "fetch_response", boom)


def test_local_sample(no_network, capsys):
    code = cli.main(["--cve", CVE, "--input", str(SAMPLE)])
    out = capsys.readouterr()
    report = json.loads(out.out)
    assert code == 0 and out.err == ""
    assert report["variant"] == 12
    assert report["decision"] == "other"
    assert report["observed"] == "HIGH"


def test_local_boundary_review(tmp_path, no_network, capsys):
    path = tmp_path / "r.json"
    path.write_text(json.dumps(make_payload(make_metric(6.0, "LOW"))), encoding="utf-8")
    assert cli.main(["--cve", CVE, "--input", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "review"


def test_invalid_json_file(tmp_path, capsys):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    assert cli.main(["--cve", CVE, "--input", str(path)]) == 1
    out = capsys.readouterr()
    assert out.out == "" and "Помилка" in out.err


def test_missing_file(tmp_path, capsys):
    assert cli.main(["--cve", CVE, "--input", str(tmp_path / "none.json")]) == 1
    assert "Помилка" in capsys.readouterr().err


def test_data_error_exit_1(tmp_path, capsys):
    path = tmp_path / "d.json"
    path.write_text(json.dumps({"vulnerabilities": "x"}), encoding="utf-8")
    assert cli.main(["--cve", CVE, "--input", str(path)]) == 1
    assert "Помилка даних" in capsys.readouterr().err


@pytest.mark.parametrize(
    "cve", ["cve-2099-10001", "CVE-2099-1", "CVE-99-10001", "xCVE-2099-10001"]
)
def test_invalid_cve(cve, capsys):
    assert cli.main(["--cve", cve]) == 2
    assert capsys.readouterr().out == ""


def test_missing_cve_arg():
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2


@pytest.mark.parametrize("bad", [0, 16, True, "12", None])
def test_invalid_variant(monkeypatch, bad, capsys):
    monkeypatch.setattr(cli, "VARIANT_NUMBER", bad)
    assert cli.main(["--cve", CVE]) == 2


def test_remote_mode_uses_fetch(monkeypatch, capsys):
    payload = {"vulnerabilities": []}
    monkeypatch.setattr(api_client, "fetch_response", lambda cve: payload)
    assert cli.main(["--cve", CVE]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "not_found"


def test_http_404_is_error_not_not_found(monkeypatch, capsys):
    class R:
        status_code = 404

    def fake(cve):
        raise requests.exceptions.HTTPError("secret", response=R())

    monkeypatch.setattr(api_client, "fetch_response", fake)
    assert cli.main(["--cve", CVE]) == 1
    out = capsys.readouterr()
    assert out.out == "" and "404" in out.err and "not_found" not in out.err


def test_network_error_does_not_leak(monkeypatch, capsys):
    def fake(cve):
        raise requests.exceptions.ConnectionError("apiKey=secret-123")

    monkeypatch.setattr(api_client, "fetch_response", fake)
    assert cli.main(["--cve", CVE]) == 1
    out = capsys.readouterr()
    assert "secret-123" not in out.err and "secret-123" not in out.out