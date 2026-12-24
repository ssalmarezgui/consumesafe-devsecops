# ConsumeSafe — DevSecOps Shift-Left & Cloud-Native Security

[![DevSecOps Shift-Left CI](https://github.com/ssalmarezgui/consumesafe-devsecops/actions/workflows/ci-security.yml/badge.svg)](https://github.com/ssalmarezgui/consumesafe-devsecops/actions/workflows/ci-security.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Hardened-009688?logo=fastapi&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-PSS%20Restricted-326CE5?logo=kubernetes&logoColor=white)
![GHCR](https://img.shields.io/badge/Registry-GHCR-181717?logo=github&logoColor=white)

Industrialisation de l'application web **ConsumeSafe** (Python 3.12 / FastAPI) selon une approche **DevSecOps Shift-Left & Défense en Profondeur** : chaque Pull Request est filtrée par une chaîne automatisée de **9 contrôles de sécurité**, publiée sur **GitHub Container Registry (GHCR)** uniquement après validation, déployable sur **Kubernetes (`restricted`)** et supervisée au runtime par **Falco**.

---

## Architecture DevSecOps

```mermaid
flowchart LR
    DEV["Pull Request<br/>(feature/**)"] --> CI["GitHub Actions CI<br/>(Node.js 24 / actions v7)"]
    subgraph GATES["Quality Gates Shift-Left (9 contrôles)"]
        direction TB
        J1["1. Pytest — Tests & En-têtes HTTP"]
        J2["2. Gitleaks — Secrets Git"]
        J3["3. pip-audit — SCA Python"]
        J4["4. Semgrep — SAST app/"]
        J5["5. Hadolint — Lint Dockerfile"]
        J6["6. Trivy Image — CVE OS & Libs"]
        J7["7. Trivy Config — Audit k8s/"]
        J8["8. Kyverno CEL — Policy-as-Code"]
        J9["9. Falco -V — Règles Runtime"]
    end
    CI --> GATES
    J6 -->|"main uniquement<br/>0 CVE HIGH/CRITICAL"| GHCR["GHCR (Public)<br/>Épinglage @sha256"]
    GHCR --> K8S["Kubernetes<br/>PSS restricted + Zero-Trust"]
    K8S --> FALCO["Falco (modern_ebpf)<br/>Détection syscalls"]
```

---

## Chaîne CI/CD & Défense en Profondeur

| Couche | Outil / Mécanisme | Rôle & Critère de blocage |
| :--- | :--- | :--- |
| **Code & HTTP** | **Pytest** | Tests fonctionnels et vérification des en-têtes HTTP de sécurité. |
| **Secrets** | **Gitleaks `v8.24.2`** | Scan complet de l'historique Git (`fetch-depth: 0`) avec masquage `--redact`. |
| **Dépendances (SCA)** | **pip-audit** | Détection de CVE sur les dépendances (`requirements-dev.txt`). |
| **Code (SAST)** | **Semgrep** | Analyse statique bloquante (`--config auto --error app/`). |
| **Conteneur (Lint)** | **Hadolint (`v3.5.0`)** | Vérification stricte du `Dockerfile` multi-stage (`failure-threshold: info`). |
| **Conteneur (CVE)** | **Trivy (`v0.36.0`)** | Blocage sur `CRITICAL,HIGH` corrigeables avant push vers **GHCR**. |
| **Orchestration (Audit)** | **Trivy Config (`v0.36.0`)** | Scan des mauvaises configurations Kubernetes dans `k8s/`. |
| **Gouvernance (PaC)** | **Kyverno CLI `v1.20.0`** | `ValidatingPolicy` **CEL** (`policies.kyverno.io/v1`) vérifiée par SHA-256 : pas de `:latest`, non-root, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, limites CPU/RAM. |
| **Runtime (Détection)** | **Falco `0.45.2`** | Règles personnalisées validées en CI (`falco -V`) et configurées pour la sonde `modern_ebpf` en moindre privilège. |

---

## Choix de sécurité clés

- **Moindre privilège CI/CD** : permission globale `contents: read` ; `packages: write` est accordée uniquement au job de publication GHCR et limitée à la branche `main`.
- **Chaîne d'approvisionnement (Supply Chain)** :
  - `aquasecurity/trivy-action` épinglé sur `v0.36.0` (release post-incident tags `< 0.35.0`).
  - `kyverno-cli` vérifié par empreinte `SHA-256` avant exécution.
  - Actions GitHub `checkout` et `setup-python` migrées vers `v7` (support natif Node.js 24).
  - Image Kubernetes épinglée sur le digest immuable **`linux/amd64`** : `ghcr.io/ssalmarezgui/consumesafe-devsecops@sha256:dddb94a085fcee0141af70ad3c5a36b8e76be27b2df6ace8816a8842115d559a`.
- **Conteneur durci** : build multi-stage (`python:3.12-slim`), séparation des dépendances runtime/dev, exécution en UID/GID **`10001:10001`**, absence de `curl` et compatibilité `--read-only`.
- **Kubernetes Zero-Trust** : namespace sous **Pod Security Admission `restricted`**, `automountServiceAccountToken: false`, `capabilities.drop: ["ALL"]`, `seccompProfile: RuntimeDefault`, `NetworkPolicy` en `default-deny-all` (ingress restreint à `ingress-nginx` sur le port `8000`).

---

## Structure du dépôt

```text
.
├── .github/workflows/ci-security.yml   # Pipeline DevSecOps (9 contrôles + push GHCR)
├── app/                                # Application FastAPI, templates, assets & requirements runtime
├── k8s/                                # Manifestes durcis (Namespace, SA, Deployment, Service, NetworkPolicy)
├── policies/consumesafe-security.yaml  # ValidatingPolicy CEL (Kyverno v1.20)
├── runtime/                            # Règles Falco, valeurs Helm modern_ebpf et guide de déploiement
├── tests/                              # Suite Pytest (fonctionnel & en-têtes sécurité)
├── Dockerfile                          # Build multi-stage non-root
├── .dockerignore                       # Réduction du contexte de build
├── .gitleaks.toml                      # Configuration Gitleaks
└── requirements-dev.txt                # Dépendances de test / audit
```

---

## Démarrage rapide (local)

### 1. Lancer l'application et les tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

### 2. Construire et exécuter l'image durcie (en lecture seule)

```bash
docker build -t consumesafe:local .
docker run --rm -p 8000:8000 --read-only --tmpfs /tmp consumesafe:local
```

Vérification : `http://localhost:8000/healthz` → `{"status":"alive","service":"consumesafe"}`.

### 3. Tirer l'image validée depuis GHCR

```bash
docker pull ghcr.io/ssalmarezgui/consumesafe-devsecops:main
```

### 4. Déployer sur Kubernetes & activer Falco

```bash
kubectl apply -f k8s/
```

Consultez [`runtime/README.md`](runtime/README.md) pour installer Falco (`modern_ebpf`) et déclencher une alerte de démonstration.

---

## Améliorations futures

- Signature cryptographique des images GHCR (**Cosign** keyless) et vérification d'attestation dans Kyverno.
- Déploiement declaratif de Falco via le **Falco Operator** avec export des alertes via **Falcosidekick** vers Loki / Slack.
- Pipeline **GitOps** (Argo CD / Flux) pour automatiser la mise à jour du digest dans `k8s/deployment.yaml`.

---

**Auteur** : Salma Rezgui — Projet DevSecOps *ConsumeSafe*