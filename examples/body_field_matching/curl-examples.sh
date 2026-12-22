#!/usr/bin/env bash
set -euo pipefail

base_url="${MOCKDOCK_BASE_URL:-http://127.0.0.1:8000}"

echo '--- sku=IN_STOCK（预期 HTTP 200）---'
curl -i -X POST "${base_url}/api/stock/check" \
  -H 'Content-Type: application/json' \
  --data-raw '{"sku":"IN_STOCK","quantity":1,"apiKey":"example-secret"}'

echo '--- sku=SOLD_OUT（预期 HTTP 409）---'
curl -i -X POST "${base_url}/api/stock/check" \
  -H 'Content-Type: application/json' \
  --data-raw '{"sku":"SOLD_OUT","quantity":1,"apiKey":"example-secret"}'

echo '--- 未知 sku（预期 HTTP 400 默认响应）---'
curl -i -X POST "${base_url}/api/stock/check" \
  -H 'Content-Type: application/json' \
  --data-raw '{"sku":"BACKORDER","quantity":1,"apiKey":"example-secret"}'
