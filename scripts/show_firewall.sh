#!/usr/bin/env bash
# Firewall check (lab host): what users may and may not do towards the servers VLAN.
x() { docker exec "clab-pco-$1" sh -c "$2"; }
try() { printf '%-46s ' "$1"; if out=$(x "$2" "$3" 2>&1) && echo "$out" | grep -q hq-srv-ok; then echo ALLOWED; else echo BLOCKED; fi; }
echo "== users (hq-pc1) -> servers 10.10.20.10"
try "HTTP  80   (policy: allowed)"  hq-pc1 "wget -qO- -T 3 http://10.10.20.10:80"
try "HTTPS 443  (policy: allowed)"  hq-pc1 "wget -qO- -T 3 http://10.10.20.10:443"
try "8080       (not in policy)"    hq-pc1 "wget -qO- -T 3 http://10.10.20.10:8080"
echo "== branch users (br-pc1) -> HQ servers over the tunnel"
try "HTTP  80   (policy: allowed)"  br-pc1 "wget -qO- -T 3 http://10.10.20.10:80"
try "8080       (not in policy)"    br-pc1 "wget -qO- -T 3 http://10.10.20.10:8080"
echo "== servers -> users (new connection from the server side)"
IP=$(x hq-pc1 "ip -4 -o addr show eth1" | awk '{print $4}' | cut -d/ -f1)
printf '%-46s ' "hq-srv ping hq-pc1 ($IP)"; x hq-srv "ping -c1 -W2 $IP >/dev/null" && echo ALLOWED || echo BLOCKED
echo "== drop counters on hq-edge (packets matched by the tightened rules)"
x hq-edge "nft list chain inet filter forward" | grep -E 'comment|dport|echo-request' | sed 's/^ *//'
