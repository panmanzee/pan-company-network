# ADR 6: Prometheus, Alertmanager and Grafana for monitoring

**Status:** accepted

## Context
Network state has to be visible and failures have to reach a person. SNMP and syslog tooling is heavy for a lab, and the
state of interest (BGP, BFD, OSPF, WireGuard) is easy to read from FRR and the kernel.

## Decision
- A small Python exporter on every router reads `vtysh` JSON, `ip` and `wg` and serves metrics on port 9100, bound to the
  management address only (not to data-plane interfaces).
- Prometheus scrapes every 5 s and evaluates alert rules; the rules have promtool unit tests that run in CI.
- Alertmanager groups alerts and sends them to a webhook receiver. In the lab this is a container that logs every
  notification, which proves delivery; a real chat is a receiver change plus a secret file.
- Grafana provisions its datasource and dashboard from files. Prometheus, Alertmanager and Grafana publish only on
  `127.0.0.1` of the lab host; the Grafana admin password comes from `GRAFANA_ADMIN_PASSWORD`.

## Consequences
- Everything is reproducible from the repository; no manual clicking.
- Monitoring sits on the management network, so it keeps working when the data plane is broken, but it is not
  protected by the firewall policy (it is out of band).
- Custom exporter code has to be maintained; a metric name change must be made in the exporter, rules and dashboard
  (a unit test checks they agree).
- Anonymous read-only Grafana is acceptable only because it is bound to localhost.
