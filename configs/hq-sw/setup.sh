#!/bin/sh
# hq access switch: Linux bridge with VLAN filtering, rendered from data/addressing.yml
set -e
ip link add br0 type bridge vlan_filtering 1 2>/dev/null || true
ip link set br0 up
# eth1 = 802.1Q trunk to the edge router
ip link set eth1 master br0 && ip link set eth1 up
bridge vlan del dev eth1 vid 1 2>/dev/null || true
bridge vlan add dev eth1 vid 10
bridge vlan add dev eth1 vid 20
bridge vlan add dev eth1 vid 30
bridge vlan add dev eth1 vid 40
bridge vlan add dev eth1 vid 99
ip link set eth2 master br0 && ip link set eth2 up
bridge vlan del dev eth2 vid 1 2>/dev/null || true
bridge vlan add dev eth2 vid 10 pvid untagged
ip link set eth3 master br0 && ip link set eth3 up
bridge vlan del dev eth3 vid 1 2>/dev/null || true
bridge vlan add dev eth3 vid 20 pvid untagged
ip link set eth4 master br0 && ip link set eth4 up
bridge vlan del dev eth4 vid 1 2>/dev/null || true
bridge vlan add dev eth4 vid 30 pvid untagged
ip link set eth5 master br0 && ip link set eth5 up
bridge vlan del dev eth5 vid 1 2>/dev/null || true
bridge vlan add dev eth5 vid 10 pvid untagged
ip link set eth6 master br0 && ip link set eth6 up
bridge vlan del dev eth6 vid 1 2>/dev/null || true
bridge vlan add dev eth6 vid 99 pvid untagged
