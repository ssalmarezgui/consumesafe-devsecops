#!/usr/bin/env bash
# =============================================================================
# Script de pré-vérification du cluster Kubernetes avant déploiement Helm
# Auteure : Zeineb | Usage : ./scripts/exposure/preflight_cluster.sh <namespace>
# =============================================================================
set -euo pipefail

NAMESPACE="${1:-app-prod}"
REQUIRED_TOOLS=(kubectl helm jq curl openssl)
INGRESS_NS="${INGRESS_NS:-ingress-nginx}"
CERT_MANAGER_NS="${CERT_MANAGER_NS:-cert-manager}"

log_info()  { printf '[INFO]  %s
' "$*"; }
log_ok()    { printf '[OK]    %s
' "$*"; }
log_warn()  { printf '[WARN]  %s
' "$*"; }
log_error() { printf '[ERROR] %s
' "$*" >&2; }

check_cli_tools() {
  local missing=0
  for tool in "${REQUIRED_TOOLS[@]}"; do
    if command -v "$tool" >/dev/null 2>&1; then
      log_ok "Outil présent : $tool"
    else
      log_error "Outil manquant : $tool"
      missing=1
    fi
  done
  if [[ "$missing" -ne 0 ]]; then
    exit 1
  fi
}

check_cluster_connectivity() {
  log_info "Vérification de la connectivité au cluster Kubernetes..."
  if ! kubectl cluster-info >/dev/null 2>&1; then
    log_error "Impossible de joindre l'API Kubernetes. Vérifiez KUBECONFIG."
    exit 1
  fi
  local ctx
  ctx="$(kubectl config current-context)"
  log_ok "Connecté au contexte : $ctx"
}

check_namespace_and_crds() {
  if kubectl get namespace "$NAMESPACE" >/dev/null 2>&1; then
    log_ok "Namespace existant : $NAMESPACE"
  else
    log_warn "Namespace $NAMESPACE absent (il sera créé via helm --create-namespace)."
  fi

  local required_crds=(
    "certificates.cert-manager.io"
    "clusterissuers.cert-manager.io"
  )
  for crd in "${required_crds[@]}"; do
    if kubectl get crd "$crd" >/dev/null 2>&1; then
      log_ok "CRD détectée : $crd"
    else
      log_warn "CRD manquante : $crd (installer cert-manager avant la partie TLS)."
    fi
  done
}

check_controllers() {
  if kubectl get pods -n "$INGRESS_NS" --no-headers 2>/dev/null | grep -q "Running"; then
    log_ok "NGINX Ingress Controller actif dans $INGRESS_NS"
  else
    log_warn "Aucun pod Ingress NGINX en état Running dans $INGRESS_NS"
  fi

  if kubectl get pods -n "$CERT_MANAGER_NS" --no-headers 2>/dev/null | grep -q "Running"; then
    log_ok "cert-manager actif dans $CERT_MANAGER_NS"
  else
    log_warn "cert-manager non détecté dans $CERT_MANAGER_NS"
  fi
}

check_cli_tools
check_cluster_connectivity
check_namespace_and_crds
check_controllers
log_ok "Pré-vérifications terminées avec succès."