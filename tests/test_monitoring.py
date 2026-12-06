"""Offline checks (also run in CI): the alert rules, dashboard and exporter agree on metric names."""
import json, pathlib, re
import yaml

M = pathlib.Path(__file__).resolve().parent.parent / "monitoring"
exporter_metrics = set(re.findall(r'"(lab_[a-z_]+)"', (M / "exporter.py").read_text()))

def used_metrics(text):
    return set(re.findall(r"\blab_[a-z_]+", text))

def test_alert_rules_only_use_exported_metrics():
    assert used_metrics((M / "alerts.yml").read_text()) <= exporter_metrics

def test_dashboard_only_uses_exported_metrics():
    dash = json.loads((M / "grafana/dashboards/lab.json").read_text())
    exprs = " ".join(t["expr"] for p in dash["panels"] for t in p["targets"])
    assert used_metrics(exprs) <= exporter_metrics

def test_dashboard_panels_use_provisioned_datasource():
    ds = yaml.safe_load((M / "grafana/provisioning/datasources/prometheus.yml").read_text())["datasources"][0]
    dash = json.loads((M / "grafana/dashboards/lab.json").read_text())
    assert all(p["datasource"]["uid"] == ds["uid"] for p in dash["panels"])

def test_every_alert_has_a_summary():
    for g in yaml.safe_load((M / "alerts.yml").read_text())["groups"]:
        for r in g["rules"]:
            assert r["annotations"]["summary"] and r["labels"]["severity"]

def test_prometheus_scrapes_every_router():
    cfg = yaml.safe_load((M / "prometheus.yml").read_text())
    targets = {t for j in cfg["scrape_configs"] for s in j["static_configs"] for t in s["targets"]}
    assert targets == {f"clab-pco-{n}:9100" for n in ("isp-pe1", "isp-pe2", "hq-edge", "br-edge")}

def test_prometheus_sends_alerts_to_the_alertmanager_that_posts_to_the_webhook():
    cfg = yaml.safe_load((M / "prometheus.yml").read_text())
    assert cfg["alerting"]["alertmanagers"][0]["static_configs"][0]["targets"] == ["clab-pco-alertmanager:9093"]
    am = yaml.safe_load((M / "alertmanager.yml").read_text())
    assert am["receivers"][0]["webhook_configs"][0]["url"] == "http://clab-pco-alert-webhook:8080/alert"

def test_dashboard_has_a_bfd_panel_and_every_alert_has_a_promtool_case():
    dash = json.loads((M / "grafana/dashboards/lab.json").read_text())
    assert any("lab_bfd_peer_up" in t["expr"] for p in dash["panels"] for t in p["targets"])
    tested = {c["alertname"] for g in yaml.safe_load((M / "alerts.test.yml").read_text())["tests"] for c in g["alert_rule_test"]}
    defined = {r["alert"] for g in yaml.safe_load((M / "alerts.yml").read_text())["groups"] for r in g["rules"]}
    assert defined <= tested, f"alerts without a promtool unit test: {sorted(defined - tested)}"
