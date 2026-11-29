#!/bin/sh
mkdir -p /www
echo internet-ok > /www/index.html
busybox httpd -h /www -p 80
