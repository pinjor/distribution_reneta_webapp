#!/bin/sh
# Runs once when the web container starts (nginx image entrypoint hook).
# Reloads nginx every 6 hours so a certificate renewed by the certbot service is picked up.
(
  while :; do
    sleep 6h
    nginx -s reload >/dev/null 2>&1 || true
  done
) &
