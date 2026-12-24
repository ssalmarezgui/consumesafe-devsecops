# Sécurité Runtime — Falco (ConsumeSafe)

Ce dossier complète la chaîne Shift-Left par de la **détection d'anomalies au runtime** sur les appels système Linux (*syscalls*) via **Falco `0.45.2`**.

- `falco-rules.yaml` : règles de détection personnalisées validées en CI via `falco -V`.
- `falco-values.yaml` : configuration Helm utilisant la sonde `modern_ebpf` en mode moindre privilège (`leastPrivileged: true`).

## Validation syntaxique locale (Shift-Left)

```bash
docker run --rm \
  -v "$(pwd)/runtime/falco-rules.yaml:/etc/falco/rules.d/consumesafe-rules.yaml:ro" \
  falcosecurity/falco:0.45.2 \
  falco -V /etc/falco/rules.d/consumesafe-rules.yaml
```

## Déploiement sur un cluster Kubernetes (Helm)

> **Note d'architecture (2026)** : le chart Helm `falcosecurity/falco` reste pleinement maintenu pour les déploiements courants. Pour un pilotage 100 % déclaratif par CRD (*Custom Resources*), Falcosecurity recommande progressivement la migration vers le **Falco Operator** (`0.3.0`, chart `falco-operator` `0.2.0`).

```bash
helm repo add falcosecurity [https://falcosecurity.github.io/charts](https://falcosecurity.github.io/charts)
helm repo update

helm install falco falcosecurity/falco \
  --version 9.2.2 \
  --namespace falco \
  --create-namespace \
  -f runtime/falco-values.yaml

kubectl wait pods --for=condition=Ready --all -n falco
```

## Test de déclenchement (preuve runtime)

Sur un cluster de test où `k8s/` est déployé :

```bash
# 1. Suivre les alertes dans un premier terminal
kubectl logs -l app.kubernetes.io/name=falco -n falco -f

# 2. Simuler une anomalie dans un second terminal (ouverture d'un shell)
kubectl exec -n consumesafe deploy/consumesafe -- /bin/sh -c "id"
```

Une alerte `CRITICAL` **« ConsumeSafe Shell Spawned »** doit apparaître dans les logs Falco.

## Extensions recommandées en production

- **Enrichissement Kubernetes (`k8smeta`)** : déployer `k8s-metacollector` avec le plugin `k8smeta` pour enrichir les alertes avec les champs `k8smeta.pod.name` et `k8smeta.ns.name`.
- **Alerting / SIEM (`Falcosidekick`)** : activer `--set falcosidekick.enabled=true` (branche stable `2.35.1` ; la v3 est en bêta `3.0.0-beta.1`) pour router les alertes vers Slack, Teams, Loki ou OTLP.