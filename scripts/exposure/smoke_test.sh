#!/usr/bin/env bash
# =============================================================================
# Smoke Tests post-déploiement (Disponibilité, API, Headers sécurité, Latence)
# Auteure : Zeineb | Usage : ./scripts/exposure/smoke_test.sh https://app.example.com
# =============================================================================
set -euo pipefail

BASE_URL="${1:-}"
MAX_LATENCY_MS="${MAX_LATENCY_MS:-1500}"

if [[ -z "$BASE_URL" ]]; then
  echo "Usage : $0 <https://domaine>" >&2
  exit 1
fi

PASS=0
FAIL=0

assert_http_200() {
  local name="$1"
  local url="$2"
  local result code time_s time_ms
  result="$(curl -s -o /dev/null -w '%{http_code} %{time_total}' --max-time 10 "$url" || echo "000 0")"
  code="$(echo "$result" | awk '{print $1}')"
  time_s="$(echo "$result" | awk '{print $2}')"
  time_ms="$(awk -v t="$time_s" 'BEGIN { printf "%d", t * 1000 }')"

  if [[ "$code" -eq 200 ]]; then
    printf '[PASS] %s -> HTTP %s (%sms)
' "$name" "$code" "$time_ms"
    PASS=$((PASS + 1))
    if [[ "$time_ms" -gt "$MAX_LATENCY_MS" ]]; then
      printf '[WARN] Latence élevée sur %s : %sms > %sms
' "$name" "$time_ms" "$MAX_LATENCY_MS"
    fi
  else
    printf '[FAIL] %s -> HTTP %s (%sms)
' "$name" "$code" "$time_ms" >&2
    FAIL=$((FAIL + 1))
  fi
}

assert_security_header() {
  local header_name="$1"
  local headers="$2"
  if echo "$headers" | grep -qi "^${header_name}:"; then
    printf '[PASS] Header de sécurité présent : %s
' "$header_name"
    PASS=$((PASS + 1))
  else
    printf '[FAIL] Header de sécurité manquant : %s
' "$header_name" >&2
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Smoke tests SRE / Sécurité sur ${BASE_URL} ==="
assert_http_200 "Frontend accueil" "${BASE_URL}/"
assert_http_200 "Backend readiness" "${BASE_URL}/api/health/ready"
assert_http_200 "Backend liveness" "${BASE_URL}/api/health/live"

HEADERS="$(curl -sI --max-time 10 "${BASE_URL}/" || true)"
assert_security_header "strict-transport-security" "$HEADERS"
assert_security_header "x-content-type-options" "$HEADERS"
assert_security_header "x-frame-options" "$HEADERS"
assert_security_header "referrer-policy" "$HEADERS"

echo "=== Bilan : ${PASS} réussi(s), ${FAIL} échec(s) ==="
if [[ "$FAIL" -gt 0 ]]; then
  exit 1
fi