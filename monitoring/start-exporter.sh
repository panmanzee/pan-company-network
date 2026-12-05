#!/bin/sh
# start the exporter in the background (run by containerlab exec)
setsid nohup python3 /exporter.py > /tmp/exporter.log 2>&1 &
