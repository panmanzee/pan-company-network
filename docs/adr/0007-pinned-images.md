# ADR 7: Pin container images by digest, apk packages by version

**Status:** accepted

## Context
A tag such as `alpine:3.20` or `grafana:11.3.0` can be re-pushed, and an unpinned `apk add` takes whatever the
repository holds on the build day. Two runs of the lab a month apart could then test different software, and a
compromised upstream tag would flow straight into the routers.

## Decision
- Every image in `lab/company.clab.yml` and `scripts/promtool.sh` is `name:tag@sha256:<digest>`. The tag stays for
  readability; Docker resolves by the digest.
- `images/frr/Dockerfile` starts `FROM quay.io/frrouting/frr:10.7.1@sha256:...` and installs the extra tools with
  exact `apk` versions (`nftables=1.1.3-r0`, ...).
- `tests/test_hygiene.py` fails when a node image has no digest or an `apk add` package has no version.
- The Grafana admin password keeps a deliberate local-only default (`lab`, overridable with `GRAFANA_ADMIN_PASSWORD`);
  the port is bound to `127.0.0.1`, and the hygiene test allows exactly that one literal and nothing else.

## Consequences
- Reproducible: the same repository state builds and runs the same software.
- Updating is a conscious change: pull the new tag, copy the new digest, rebuild, rerun the tests.
- Alpine keeps only current package versions in its repositories, so a pinned `apk` version eventually disappears and
  the build fails loudly. That is the intended signal to bump the base digest and the versions together; the
  alternative (a silent upgrade) would defeat the pin.
