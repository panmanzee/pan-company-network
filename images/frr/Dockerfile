# FRR router image with the extra tools a real edge needs (nftables, tcpdump, iproute2)
ARG FRR_VERSION=10.7.1
FROM quay.io/frrouting/frr:${FRR_VERSION}
RUN apk add --no-cache nftables iproute2 tcpdump iputils wireguard-tools-wg dnsmasq
