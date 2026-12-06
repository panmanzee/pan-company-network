#!/bin/sh
# hq-edge setup, rendered from data/addressing.yml by scripts/render.py - do not edit by hand
set -e
sysctl -w net.ipv4.ip_forward=1
ip route del default dev eth0 2>/dev/null || true      # mgmt default would beat the BGP default
ip addr replace 192.0.2.2/30 dev eth1
ip addr replace 192.0.2.14/30 dev eth3
ip addr replace 198.51.100.1/32 dev lo                  # public NAT / VPN endpoint address
ip link set eth2 up
ip link add link eth2 name eth2.10 type vlan id 10 2>/dev/null || true
ip addr replace 10.10.10.1/24 dev eth2.10
ip link set eth2.10 up
ip link add link eth2 name eth2.20 type vlan id 20 2>/dev/null || true
ip addr replace 10.10.20.1/24 dev eth2.20
ip link set eth2.20 up
ip link add link eth2 name eth2.30 type vlan id 30 2>/dev/null || true
ip addr replace 10.10.30.1/24 dev eth2.30
ip link set eth2.30 up
ip link add link eth2 name eth2.40 type vlan id 40 2>/dev/null || true
ip addr replace 10.10.40.1/24 dev eth2.40
ip link set eth2.40 up
ip link add link eth2 name eth2.99 type vlan id 99 2>/dev/null || true
ip addr replace 10.10.99.1/24 dev eth2.99
ip link set eth2.99 up
# site-to-site WireGuard: this node's private key and the peer's public key are mounted read-only
# from lab/keys (git-ignored, created once by scripts/lab.sh, rotated with `lab.sh rekey`)
ip link add wg0 type wireguard 2>/dev/null || true
wg set wg0 listen-port 51820 private-key /keys/hq-edge.key \
  peer "$(cat /keys/br-edge.pub)" endpoint 198.51.100.17:51820 \
  allowed-ips 10.255.0.0/30,10.20.0.0/16,224.0.0.5/32 persistent-keepalive 10
ip addr replace 10.255.0.1/30 dev wg0
ip link set wg0 mtu 1420 up
# FRR started before the public address existed: re-attach the SET-SRC route-map so the BGP default gets src 198.51.100.1
vtysh -c 'conf t' -c 'no ip protocol bgp route-map SET-SRC' -c 'ip protocol bgp route-map SET-SRC'
nft -f /etc/nftables.nft
dnsmasq --conf-file=/etc/dnsmasq.conf
dnsmasq --conf-file=/etc/dnsmasq-guest.conf
cat /etc/dnsmasq.conf /etc/dnsmasq-guest.conf | md5sum > /run/dnsmasq.conf.md5   # lets ansible restart dnsmasq only when its config changes
