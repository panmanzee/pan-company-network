#!/usr/bin/env bash
# Commands used by docs/WALKTHROUGH.md, run against the live lab (after validate.sh / lab.sh up).
x() { echo "\$ docker exec clab-pco-$1 $2"; docker exec "clab-pco-$1" sh -c "$2"; echo; }
x hq-pc1 'ip -4 addr show eth1 | grep inet'
x hq-pc1 'ip route'
x hq-pc1 'nslookup srv.hq.lab 10.10.10.1'
x br-pc1 'nslookup srv.hq.lab 10.20.10.1'
x hq-pc1 'wget -qO- -T 3 http://203.0.113.10'
x hq-pc1 'ping -c 3 203.0.113.10'
echo '$ (isp-pe1 capture while hq-pc1 pings the internet)'
docker exec clab-pco-isp-pe1 sh -c 'timeout 5 tcpdump -lni eth3 -c 2 icmp 2>/dev/null' &
sleep 1; docker exec clab-pco-hq-pc1 ping -c 2 -W 2 203.0.113.10 >/dev/null; wait; echo
x hq-edge 'nft list table ip nat'
x hq-edge 'ip -d link show eth2.10 | sed -n 1,3p'
x hq-sw 'bridge vlan show'
x br-edge 'vtysh -c "show ip ospf neighbor"'
x br-edge 'vtysh -c "show ip route ospf"'
x br-pc1 'wget -qO- -T 3 http://10.10.20.10'
x hq-guest1 'ping -c 2 -W 2 10.10.20.10; true'
echo '$ (isp-pe2 capture while br-pc1 pings the HQ server: only WireGuard on the wire)'
docker exec clab-pco-isp-pe2 sh -c 'timeout 5 tcpdump -lni eth1 -c 3 udp port 51820 2>/dev/null' &
sleep 1; docker exec clab-pco-br-pc1 ping -c 2 -W 2 10.10.20.10 >/dev/null; wait; echo
x prometheus 'wget -qO- "http://localhost:9090/api/v1/query?query=lab_bgp_peer_up"'
x hq-edge 'vtysh -c "show bfd peers brief"'
