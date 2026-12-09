#!/bin/bash
exec > /dev/console 2>&1
echo "=====AGENT_NETUP_V2_START====="
sleep 25
for r in 1 2 3; do
  echo "=====ROUND $r $(date +%T)====="
  echo "---IFLIST---"; /usr/sbin/ipconfig getiflist
  echo "---IFCONFIG---"; /sbin/ifconfig -a 2>&1 | grep -E "^[a-z0-9]+: flags|inet |ether |media:|status:"
  for i in $(/usr/sbin/ipconfig getiflist 2>/dev/null); do
    /sbin/ifconfig $i up 2>/dev/null
    /usr/sbin/ipconfig set $i dhcp 2>/dev/null
  done
  sleep 8
  echo "---ADDRS---"
  for i in $(/usr/sbin/ipconfig getiflist 2>/dev/null); do
    a=$(/usr/sbin/ipconfig getifaddr $i 2>/dev/null); [ -n "$a" ] && echo "AGENT_GOTIP $i=$a"
  done
  echo "---PING---"; /sbin/ping -c 2 -t 4 1.1.1.1 2>&1 | grep -E "bytes from|packet loss|Unreach|failure"
  sleep 10
done
echo "=====AGENT_NETUP_V2_END====="
