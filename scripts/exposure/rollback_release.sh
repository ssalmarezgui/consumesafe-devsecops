#!/usr/bin/env bash
# =============================================================================
# Rollback sécurisé d'une release Helm avec vérification post-retour
# Auteure : Zeineb | Usage : ./scripts/exposure/rollback_release.sh <release> <namespace> [revision]
# =============================================================================
set -euo pipefail

RELEASE="${1:-mon-app}"
NAMESPACE="${2:-app-prod}"
REVISION="${3:-0}" # 0 = révision précédente

echo "[INFO] Historique actuel de la release '${RELEASE}' (${NAMESPACE}) :"
helm history "$RELEASE" -n "$NAMESPACE" --max 5

echo "[INFO] Lancement du rollback vers la révision : ${REVISION} (0 = précédente)..."
helm rollback "$RELEASE" "$REVISION" -n "$NAMESPACE" --wait --timeout 3m

echo "[INFO] État des déploiements après rollback :"
kubectl rollout status deployment -n "$NAMESPACE" -l "app.kubernetes.io/instance=${RELEASE}" --timeout=120s
kubectl get pods,ingress -n "$NAMESPACE"
echo "[OK] Rollback terminé et validé."