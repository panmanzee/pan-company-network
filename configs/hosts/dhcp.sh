#!/bin/sh
# Lab host: drop the containerlab mgmt default route and get an address by DHCP on eth1
ip route del default dev eth0 2>/dev/null || true
udhcpc -i eth1 -n -q -t 10 -T 2 >/tmp/udhcpc.log 2>&1
