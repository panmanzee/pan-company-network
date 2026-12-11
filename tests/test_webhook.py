"""Offline checks (also run in CI): the alert receiver survives bad input and does not listen on all interfaces."""
import http.client, importlib.util, pathlib, threading
from http.server import HTTPServer

spec = importlib.util.spec_from_file_location("webhook", pathlib.Path(__file__).resolve().parent.parent / "monitoring/webhook.py")
webhook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(webhook)


def post(tmp_path, monkeypatch, payload):
    monkeypatch.setattr(webhook, "LOG", str(tmp_path / "alerts.jsonl"))
    srv = HTTPServer(("127.0.0.1", 0), webhook.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        c.request("POST", "/alert", body=payload)
        status = c.getresponse().status
        c.request("GET", "/alerts")
        return status, c.getresponse().read().decode()
    finally:
        srv.shutdown()
        srv.server_close()


def test_valid_alert_is_logged(tmp_path, monkeypatch):
    body = b'{"alerts": [{"status": "firing", "labels": {"alertname": "BGPSessionDown", "node": "hq-edge"}, "annotations": {"summary": "down"}}]}'
    status, log = post(tmp_path, monkeypatch, body)
    assert status == 200 and '"alertname": "BGPSessionDown"' in log and '"summary": "down"' in log


def test_invalid_json_gets_400_and_nothing_is_logged(tmp_path, monkeypatch):
    status, log = post(tmp_path, monkeypatch, b"{not json")
    assert status == 400 and log == ""


def test_missing_keys_do_not_crash_the_handler(tmp_path, monkeypatch):
    status, log = post(tmp_path, monkeypatch, b'{"alerts": [{}, {"labels": null}, "x", {"status": "firing"}]}')
    assert status == 200 and log.count("\n") == 3 and '"alertname": null' in log
    status, _ = post(tmp_path, monkeypatch, b'{"alerts": 5}')
    assert status == 200
    status, _ = post(tmp_path, monkeypatch, b"[1, 2]")
    assert status == 200


def test_listens_on_the_management_address_not_all_interfaces(monkeypatch):
    monkeypatch.setattr(webhook.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    assert webhook.mgmt_ip() == "127.0.0.1"
    out = type("R", (), {"stdout": '[{"addr_info": [{"local": "172.20.20.9"}]}]'})()
    monkeypatch.setattr(webhook.subprocess, "run", lambda *a, **k: out)
    assert webhook.mgmt_ip() == "172.20.20.9"
