Output "docs/demo/failover.gif"

Set Shell "bash"
Set FontSize 14
Set Width 1200
Set Height 720
Set Padding 14
Set Theme "Catppuccin Mocha"
Set TypingSpeed 18ms
Set Framerate 20

# Clean prompt with no local paths or hostnames
Hide
Type "export PS1='\[\e[1;32mlab\e[0m\]$ ' && unset PROMPT_COMMAND && rm -f /tmp/demo-ping.log && clear"
Enter
Sleep 400ms
Show

# 1. Deploy containerlab topology and wait for BGP/BFD/OSPF convergence
Type "./scripts/lab.sh up"
Enter
Sleep 2s
Hide
Wait+Line@45s /lab\$/
Sleep 300ms
Show
Sleep 800ms

Type "./docs/demo/wait_converged.sh"
Enter
Wait+Screen@40s /default nhid/
Sleep 2.5s

# 2. Launch tmux split terminal:
#    left pane  = continuous ping from branch host (br-pc1) to HQ server (10.10.20.10) over WireGuard
#    right pane = BFD silent WAN failure on primary uplink + restore
Hide
Type "tmux -f docs/demo/tmux.conf new-session -s demo"
Enter
Sleep 800ms
Type "tmux select-pane -T 'Branch -> HQ Tunnel Ping (br-pc1 -> 10.10.20.10)'"
Enter
Type "tmux split-window -h"
Enter
Sleep 400ms
Type "tmux select-pane -T 'WAN Failover Control (hq-edge / isp-pe1)'"
Enter
Type "tmux select-pane -t 0"
Enter
Type "tmux pipe-pane -t 0 -o 'cat > /tmp/demo-ping.log'"
Enter
Type "clear"
Enter
Type "tmux send-keys -t 1 'clear' Enter"
Enter
Sleep 400ms
Show

# Start continuous ping in left pane (every 0.2s)
Type "docker exec clab-pco-br-pc1 ping -i 0.2 -W 1 10.10.20.10"
Enter
Sleep 2.5s

# Switch to right pane and trigger silent WAN failure (nft drop on isp-pe1 eth1, interface stays UP)
Ctrl+b
Type "o"
Sleep 300ms
Type "./docs/demo/bfd_cut.sh"
Enter
Wait+Screen@20s /BFD 192\.0\.2\.1: down/
Sleep 4s

# Restore primary WAN link and verify failback
Type "./docs/demo/bfd_restore.sh"
Enter
Wait+Screen@20s /Primary restored/
Sleep 2.5s

# Switch back to left pane, stop ping, and measure exact lost packets
Ctrl+b
Type "o"
Sleep 300ms
Ctrl+c
Sleep 600ms
Type "python3 docs/demo/ping_summary.py /tmp/demo-ping.log"
Enter
Sleep 3s

# Exit tmux cleanly
Hide
Type "tmux kill-session -t demo"
Enter
Sleep 400ms
Type "clear"
Enter
Sleep 200ms
Show

# 3. Destroy the lab
Type "./scripts/lab.sh down"
Enter
Wait+Line@30s /lab\$/
Sleep 1.5s
