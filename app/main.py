from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG_PATH = BASE_DIR / "products.json"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="ConsumeSafe",
    description="Guide indépendant des alternatives locales tunisiennes",
    version="1.1.0",
    docs_url="/api/docs",
    redoc_url=None,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Any) -> Any:
    """Ajoute les en-têtes de sécurité HTTP (CSP sans script inline, nosniff, anti-clickjacking)."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none';"
    )
    return response


def get_catalog_path() -> Path:
    """Retourne le chemin du catalogue (surchargeable par ConfigMap Kubernetes)."""
    custom_path = os.getenv("PRODUCTS_FILE")
    return Path(custom_path) if custom_path else DEFAULT_CATALOG_PATH


def load_products() -> list[dict[str, Any]]:
    """Charge le catalogue JSON local en lecture seule."""
    with get_catalog_path().open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, list):
        raise ValueError("Le catalogue products.json doit contenir une liste d'objets.")
    return data


def filter_products(
    products: list[dict[str, Any]],
    query: str = "",
    category: str = "Tout",
    status: str = "all",
) -> list[dict[str, Any]]:
    """Filtre les produits par mot-clé, rayon et statut (boycott, partnership, safe)."""
    q_norm = query.strip().lower()
    cat_norm = category.strip().lower()
    stat_norm = status.strip().lower()

    results: list[dict[str, Any]] = []
    for item in products:
        if cat_norm and cat_norm != "tout" and item.get("category", "").lower() != cat_norm:
            continue
        if stat_norm and stat_norm != "all" and item.get("status", "").lower() != stat_norm:
            continue
        if q_norm:
            blob = " ".join(
                str(item.get(k, "")) for k in ("brand", "category", "origin", "reason", "alternative")
            ).lower()
            if q_norm not in blob:
                continue
        results.append(item)
    return results


def compute_stats(products: list[dict[str, Any]]) -> dict[str, Any]:
    """Calcule les compteurs par statut et par rayon."""
    categories = ["Boissons", "Laitier", "Épicerie", "Hygiène"]
    category_summary = []
    for cat in categories:
        cat_items = [p for p in products if p.get("category") == cat]
        safe_brands = [p["brand"] for p in cat_items if p.get("status") == "safe"]
        category_summary.append(
            {
                "name": cat,
                "total": len(cat_items),
                "safe_count": len(safe_brands),
                "safe_brands": safe_brands,
            }
        )

    return {
        "total": len(products),
        "boycott": sum(1 for p in products if p.get("status") == "boycott"),
        "partnership": sum(1 for p in products if p.get("status") == "partnership"),
        "safe": sum(1 for p in products if p.get("status") == "safe"),
        "categories": category_summary,
    }


@app.get("/", response_class=HTMLResponse)
async def duel_page(
    request: Request,
    q: str = Query(default="", max_length=80),
    category: str = Query(default="Tout", max_length=40),
    status: str = Query(default="all", max_length=20),
) -> HTMLResponse:
    """Page 1 : Le Duel des Alternatives."""
    products = load_products()
    results = filter_products(products, query=q, category=category, status=status)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "duel",
            "products": products,
            "results": results,
            "stats": compute_stats(products),
            "query": q,
            "selected_category": category,
            "selected_status": status,
            "categories": ["Tout", "Boissons", "Laitier", "Épicerie", "Hygiène"],
        },
    )


@app.get("/panier", response_class=HTMLResponse)
async def panier_page(request: Request) -> HTMLResponse:
    """Page 2 : Simulateur de Panier personnel."""
    products = load_products()
    return templates.TemplateResponse(
        request=request,
        name="panier.html",
        context={
            "active_page": "panier",
            "products": products,
            "stats": compute_stats(products),
        },
    )


@app.get("/rayons", response_class=HTMLResponse)
async def rayons_page(request: Request) -> HTMLResponse:
    """Page 3 : Explorateur des Rayons & Marques tunisiennes indépendantes."""
    products = load_products()
    champions = [p for p in products if p.get("champion") is True]
    return templates.TemplateResponse(
        request=request,
        name="rayons.html",
        context={
            "active_page": "rayons",
            "products": products,
            "stats": compute_stats(products),
            "champions": champions,
        },
    )


@app.get("/api/products")
async def api_products(
    q: str = Query(default="", max_length=80),
    category: str = Query(default="Tout", max_length=40),
    status: str = Query(default="all", max_length=20),
) -> dict[str, Any]:
    """Point d'entrée API JSON pour les tests et intégrations."""
    products = load_products()
    results = filter_products(products, query=q, category=category, status=status)
    return {"count": len(results), "stats": compute_stats(products), "products": results}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Sonde Kubernetes Liveness."""
    return {"status": "alive", "service": "consumesafe"}


@app.get("/readyz")
async def readyz() -> JSONResponse:
    """Sonde Kubernetes Readiness."""
    try:
        products = load_products()
        if not products:
            raise HTTPException(status_code=503, detail="Catalogue vide")
        return JSONResponse(status_code=200, content={"status": "ready", "catalog_items": len(products)})
    except Exception as exc:
        return JSONResponse(status_code=503, content={"status": "unavailable", "reason": str(exc)})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)