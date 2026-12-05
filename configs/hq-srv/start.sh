#!/bin/sh
# HQ server (VLAN 20, static): small web page for internal reachability tests
ip route del default dev eth0 2>/dev/null || true
ip addr add 10.10.20.10/24 dev eth1
ip route replace default via 10.10.20.1
mkdir -p /www && echo hq-srv-ok > /www/index.html
busybox httpd -h /www -p 80
busybox httpd -h /www -p 443     # plain HTTP on 443: only here to test the firewall port rule
busybox httpd -h /www -p 8080    # not in the allowed list: must be blocked from users
