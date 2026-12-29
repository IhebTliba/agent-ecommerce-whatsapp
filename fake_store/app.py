"""Faux magasin : imite une partie de l'API REST de WooCommerce (v3).

Il sert au développement et aux tests, sans jamais toucher à une vraie boutique.
Variables utiles : FAKE_LATENCY_MS (lenteur simulée), FAKE_ERROR_RATE (pannes simulées, de 0 à 1).
"""
import asyncio
import json
import os
import random
import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONSUMER_KEY = os.getenv("STORE_CONSUMER_KEY", "ck_dev")
CONSUMER_SECRET = os.getenv("STORE_CONSUMER_SECRET", "cs_dev")
LATENCY_MS = int(os.getenv("FAKE_LATENCY_MS", "0"))
ERROR_RATE = float(os.getenv("FAKE_ERROR_RATE", "0"))

# Chargement en mémoire : produits, variations (indexées par id) et commandes
PRODUCTS: dict[int, dict] = {}
VARIATIONS: dict[int, dict] = {}
for product in json.loads((DATA_DIR / "catalog.json").read_text(encoding="utf-8")):
    variations = product.pop("variations")
    product["variations"] = [v["id"] for v in variations]  # WooCommerce ne renvoie que les ids
    PRODUCTS[product["id"]] = product
    for variation in variations:
        VARIATIONS[variation["id"]] = {**variation, "parent_id": product["id"]}
ORDERS = {o["id"]: o for o in json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))}

security = HTTPBasic()


def check_keys(credentials: HTTPBasicCredentials = Depends(security)) -> None:
    """Même authentification que WooCommerce : clé et secret API en Basic Auth."""
    good_key = secrets.compare_digest(credentials.username, CONSUMER_KEY)
    good_secret = secrets.compare_digest(credentials.password, CONSUMER_SECRET)
    if not (good_key and good_secret):
        raise HTTPException(status_code=401, detail="Clés API invalides")


app = FastAPI(title="Faux magasin WooCommerce", dependencies=[Depends(check_keys)])
API = "/wp-json/wc/v3"


@app.middleware("http")
async def chaos(request: Request, call_next):
    """Simule une API lente ou en panne, pour tester la résistance de l'agent."""
    if LATENCY_MS:
        await asyncio.sleep(LATENCY_MS / 1000)
    if ERROR_RATE and random.random() < ERROR_RATE:
        return JSONResponse({"code": "fake_store_unavailable"}, status_code=503)
    return await call_next(request)


def paginate(items: list, page: int, per_page: int, response: Response) -> list:
    response.headers["X-WP-Total"] = str(len(items))  # comme WooCommerce
    start = (page - 1) * per_page
    return items[start:start + per_page]


@app.get(f"{API}/products")
def list_products(response: Response, search: str | None = None, include: str | None = None,
                  page: int = Query(1, ge=1), per_page: int = Query(10, ge=1, le=100)):
    items = list(PRODUCTS.values())
    if include:
        wanted = {int(x) for x in include.split(",") if x.strip().isdigit()}
        items = [p for p in items if p["id"] in wanted]
    if search:
        term = search.lower()
        items = [p for p in items if term in p["name"].lower() or term in p["description"].lower()]
    return paginate(items, page, per_page, response)


@app.get(f"{API}/products/{{product_id}}")
def get_product(product_id: int):
    if product_id not in PRODUCTS:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    return PRODUCTS[product_id]


@app.get(f"{API}/products/{{product_id}}/variations")
def list_variations(product_id: int, response: Response,
                    page: int = Query(1, ge=1), per_page: int = Query(10, ge=1, le=100)):
    if product_id not in PRODUCTS:
        raise HTTPException(status_code=404, detail="Produit introuvable")
    items = [VARIATIONS[v] for v in PRODUCTS[product_id]["variations"]]
    return paginate(items, page, per_page, response)


@app.get(f"{API}/orders/{{order_id}}")
def get_order(order_id: int):
    if order_id not in ORDERS:
        raise HTTPException(status_code=404, detail="Commande introuvable")
    return ORDERS[order_id]