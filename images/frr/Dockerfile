# FRR router image with the extra tools a real edge needs (nftables, tcpdump, iproute2)
# Base image pinned by digest (tag 10.7.1 as of the build). The apk packages are pinned to the versions of the
# Alpine 3.22 repositories that this base uses: if Alpine retires a version the build fails loudly instead of
# silently changing - bump the versions together with the base digest (see docs/adr/0007-pinned-images.md).
FROM quay.io/frrouting/frr:10.7.1@sha256:e995beaa50fdc9edb35eadcfefa29b7f062cc06f2b812613789b68fa541554d2
RUN apk add --no-cache nftables=1.1.3-r0 iproute2=6.15.0-r0 tcpdump=4.99.5-r1 iputils=20240905-r0 \
    wireguard-tools-wg=1.0.20250521-r0 dnsmasq=2.91-r1
