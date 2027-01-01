#!/usr/bin/env bash
# =============================================================================
# Validation DNS, certificat TLS, redirection HTTPS et expiration
# Auteure : Zeineb | Usage : ./scripts/exposure/verify_dns_tls.sh <domaine> [seuil_jours]
# =============================================================================
set -euo pipefail

DOMAIN="${1:-}"
MIN_DAYS="${2:-14}"

if [[ -z "$DOMAIN" ]]; then
  echo "Usage : $0 <domaine> [seuil_jours_expiration]" >&2
  exit 1
fi

log_info()  { printf '[INFO]  %s
' "$*"; }
log_ok()    { printf '[OK]    %s
' "$*"; }
log_fail()  { printf '[FAIL]  %s
' "$*" >&2; }

check_dns() {
  log_info "Résolution DNS pour $DOMAIN..."
  local resolved=""
  if command -v dig >/dev/null 2>&1; then
    resolved="$(dig +short A "$DOMAIN" | head -n 5 || true)"
  elif command -v getent >/dev/null 2>&1; then
    resolved="$(getent ahosts "$DOMAIN" | awk '{print $1}' | sort -u | head -n 5 || true)"
  fi
  if [[ -z "$resolved" ]]; then
    log_fail "Aucune adresse IP résolue pour $DOMAIN."
    exit 1
  fi
  log_ok "Adresses IP détectées : $(echo "$resolved" | tr '
' ' ')"
}

check_http_redirect() {
  log_info "Vérification de la redirection HTTP -> HTTPS..."
  local status location
  status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "http://${DOMAIN}/" || echo "000")"
  location="$(curl -sI --max-time 10 "http://${DOMAIN}/" | awk 'tolower($1)=="location:"{print $2}' | tr -d '
' || true)"
  if [[ "$status" =~ ^30[1278]$ ]] && [[ "$location" == https://* ]]; then
    log_ok "Redirection HTTP -> HTTPS active ($status -> $location)"
  else
    log_fail "Redirection HTTPS absente ou incorrecte (HTTP $status, Location: ${location:-aucune})"
    exit 1
  fi
}

check_tls_certificate() {
  log_info "Inspection du certificat TLS sur ${DOMAIN}:443..."
  local cert_info end_date issuer expiry_epoch now_epoch days_left
  cert_info="$(echo | openssl s_client -servername "$DOMAIN" -connect "${DOMAIN}:443" 2>/dev/null || true)"
  if [[ -z "$cert_info" ]]; then
    log_fail "Échec de la négociation TLS avec ${DOMAIN}:443"
    exit 1
  fi

  end_date="$(echo "$cert_info" | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)"
  issuer="$(echo "$cert_info" | openssl x509 -noout -issuer 2>/dev/null | cut -d= -f2- || true)"
  if [[ -z "$end_date" ]]; then
    log_fail "Impossible de lire la date d'expiration du certificat."
    exit 1
  fi

  expiry_epoch="$(date -d "$end_date" +%s 2>/dev/null || date -j -f "%b %d %T %Y %Z" "$end_date" +%s)"
  now_epoch="$(date +%s)"
  days_left=$(( (expiry_epoch - now_epoch) / 86400 ))

  log_ok "Émetteur TLS : $issuer"
  log_ok "Validité restante : ${days_left} jour(s) (expiration : $end_date)"
  if [[ "$days_left" -lt "$MIN_DAYS" ]]; then
    log_fail "ALERTE : le certificat expire dans moins de ${MIN_DAYS} jours !"
    exit 1
  fi
}

check_dns
check_http_redirect
check_tls_certificate
log_ok "Contrôle DNS & TLS validé pour $DOMAIN."