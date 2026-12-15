from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.main import app  # noqa: E402

client = TestClient(app)


def test_healthz_liveness() -> None:
    """Vérifie que la sonde Kubernetes Liveness répond 200 OK."""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "alive", "service": "consumesafe"}


def test_readyz_readiness() -> None:
    """Vérifie que la sonde Kubernetes Readiness valide le catalogue JSON."""
    response = client.get("/readyz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["catalog_items"] >= 20


def test_readyz_fails_when_catalog_missing(monkeypatch) -> None:
    """Vérifie que /readyz renvoie 503 si le fichier ConfigMap est introuvable."""
    monkeypatch.setenv("PRODUCTS_FILE", "/tmp/inexistant_products.json")
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


def test_security_headers_present() -> None:
    """Vérifie la présence des en-têtes HTTP de durcissement (CSP, nosniff, X-Frame-Options)."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    csp = response.headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp


def test_pages_render_correctly() -> None:
    """Vérifie que les 3 vues HTML (Duel, Panier, Rayons) et les fichiers statiques répondent."""
    for path, expected_text in [
        ("/", "Le Duel des Alternatives"),
        ("/panier", "Mon Panier Hebdomadaire"),
        ("/rayons", "Explorateur des Rayons"),
    ]:
        res = client.get(path)
        assert res.status_code == 200
        assert expected_text in res.text

    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_api_search_and_three_tier_statuses() -> None:
    """Vérifie la recherche et les 3 statuts (boycott, partnership, safe)."""
    # 1. Marque boycottée
    res_boycott = client.get("/api/products", params={"q": "Coca-Cola"})
    assert res_boycott.status_code == 200
    data_boycott = res_boycott.json()
    assert data_boycott["count"] >= 1
    assert data_boycott["products"][0]["status"] == "boycott"

    # 2. Société locale en partenariat (Délice / Danone)
    res_partner = client.get("/api/products", params={"q": "Délice"})
    assert res_partner.status_code == 200
    data_partner = res_partner.json()
    assert data_partner["count"] >= 1
    assert any(item["status"] == "partnership" for item in data_partner["products"])

    # 3. Marque tunisienne 100 % indépendante (présente en fiche propre et en alternative)
    res_safe = client.get("/api/products", params={"q": "Vitalait"})
    assert res_safe.status_code == 200
    data_safe = res_safe.json()
    assert data_safe["count"] >= 1
    assert any(
        item["id"] == "vitalait" and item["status"] == "safe"
        for item in data_safe["products"]
    )


def test_api_filter_by_category_and_status() -> None:
    """Vérifie le filtrage combiné par rayon et par statut."""
    response = client.get("/api/products", params={"category": "Laitier", "status": "safe"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] >= 2
    assert all(
        item["category"] == "Laitier" and item["status"] == "safe"
        for item in payload["products"]
    )


def test_configmap_catalog_override(monkeypatch, tmp_path: Path) -> None:
    """Vérifie la surcharge dynamique du catalogue via PRODUCTS_FILE (simulation ConfigMap K8s)."""
    custom_catalog = tmp_path / "custom_products.json"
    custom_catalog.write_text(
        json.dumps(
            [
                {
                    "id": "test-local",
                    "brand": "Marque Test Tunisienne",
                    "category": "Boissons",
                    "status": "safe",
                    "origin": "Tunisie",
                    "reason": "Test ConfigMap",
                    "alternative": "Déjà local",
                    "alternative_id": "test-local",
                    "champion": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("PRODUCTS_FILE", str(custom_catalog))

    response = client.get("/api/products")
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["products"][0]["id"] == "test-local"