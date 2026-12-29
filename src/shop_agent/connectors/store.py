"""Connecteur vers la boutique (API REST WooCommerce v3).

C'est le seul endroit du code qui parle au magasin. Il fonctionne à l'identique
avec le faux magasin (développement) et avec un vrai WooCommerce (production).
"""
import asyncio
import time

import httpx
import structlog
from pydantic import BaseModel
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from shop_agent.core.config import Settings, get_settings
from shop_agent.core.logging import setup_logging

log = structlog.get_logger()

RETRYABLE_STATUS = {429, 500, 502, 503, 504}  # erreurs passagères : on réessaie


# ------------------------------------------------------------------ modèles

class Attribute(BaseModel):
    name: str
    option: str


class Variation(BaseModel):
    id: int
    sku: str = ""
    price: str
    stock_quantity: int | None = None
    stock_status: str
    attributes: list[Attribute]

    def attribute(self, name: str) -> str | None:
        return next((a.option for a in self.attributes if a.name == name), None)

    @property
    def color(self) -> str | None:
        return self.attribute("Couleur")

    @property
    def size(self) -> str | None:
        return self.attribute("Taille")

    @property
    def in_stock(self) -> bool:
        return self.stock_status == "instock" and (self.stock_quantity is None or self.stock_quantity > 0)


class Category(BaseModel):
    id: int
    name: str


class Tag(BaseModel):
    name: str


class Product(BaseModel):
    id: int
    name: str
    permalink: str
    description: str = ""
    price: str
    on_sale: bool = False
    categories: list[Category] = []
    tags: list[Tag] = []
    variations: list[int] = []


class Billing(BaseModel):
    first_name: str = ""
    phone: str = ""
    email: str = ""


class OrderLine(BaseModel):
    name: str
    quantity: int
    total: str


class Order(BaseModel):
    id: int
    number: str
    status: str
    date_created: str
    total: str
    currency: str = "TND"
    billing: Billing
    line_items: list[OrderLine]


# ------------------------------------------------------------------ erreurs métier

class StoreError(Exception):
    """Erreur inattendue du magasin."""


class NotFound(StoreError):
    """Produit ou commande introuvable."""


class StoreUnavailable(StoreError):
    """Le magasin ne répond pas, même après plusieurs tentatives."""


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS
    return isinstance(exc, httpx.TransportError)  # délai dépassé, connexion refusée...


def _log_retry(state: RetryCallState) -> None:
    exc = state.outcome.exception()
    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
    # Le type d'erreur et le statut suffisent : jamais l'adresse complète (elle peut contenir ce que tape un client)
    log.warning("store_retry", attempt=state.attempt_number, error=type(exc).__name__, status=status)
# ------------------------------------------------------------------ client

class StoreClient:
    def __init__(self, base_url: str, consumer_key: str, consumer_secret: str, site_url: str,
                 *, timeout_s: float = 8.0, max_attempts: int = 3):
        self._http = httpx.AsyncClient(
            base_url=f"{base_url.rstrip('/')}/wp-json/wc/v3",
            auth=(consumer_key, consumer_secret),
            timeout=httpx.Timeout(timeout_s, connect=3.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            headers={"User-Agent": "shop-agent/0.1"},
        )
        self._site_url = site_url.rstrip("/")
        self._max_attempts = max_attempts

    @classmethod
    def from_settings(cls, s: Settings) -> "StoreClient":
        return cls(s.store_base_url, s.store_consumer_key.get_secret_value(),
                   s.store_consumer_secret.get_secret_value(), s.store_site_url,
                   timeout_s=s.store_timeout_s, max_attempts=s.store_max_attempts)

    async def __aenter__(self) -> "StoreClient":
        return self

    async def __aexit__(self, *exc) -> None:
        await self._http.aclose()

    async def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        started = time.perf_counter()
        try:
            async for attempt in AsyncRetrying(
                retry=retry_if_exception(_is_retryable),
                stop=stop_after_attempt(self._max_attempts),
                wait=wait_exponential_jitter(multiplier=0.3, max=3),
                before_sleep=_log_retry,
                reraise=True,
            ):
                with attempt:
                    response = await self._http.get(path, params=params)
                    response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            log.error("store_error", path=path, status=status)
            if status == 404:
                raise NotFound(path) from exc
            if status in RETRYABLE_STATUS:
                raise StoreUnavailable(f"{status} sur {path}") from exc
            raise StoreError(f"{status} sur {path}") from exc
        except httpx.TransportError as exc:
            log.error("store_unreachable", path=path, error=repr(exc))
            raise StoreUnavailable(repr(exc)) from exc
        log.info("store_call", path=path, status=response.status_code,
                 ms=round((time.perf_counter() - started) * 1000))
        return response

    async def search_products(self, term: str, limit: int = 5) -> list[Product]:
        response = await self._get("/products", {"search": term, "per_page": limit, "status": "publish"})
        return [Product.model_validate(p) for p in response.json()]

    async def get_products(self, ids: list[int]) -> list[Product]:
        if not ids:
            return []
        params = {"include": ",".join(map(str, ids)), "per_page": min(len(ids), 100)}
        response = await self._get("/products", params)
        return [Product.model_validate(p) for p in response.json()]

    async def get_variations(self, product_id: int) -> list[Variation]:
        variations, page = [], 1
        while True:  # on parcourt toutes les pages, grâce à l'en-tête X-WP-Total
            response = await self._get(f"/products/{product_id}/variations", {"page": page, "per_page": 100})
            batch = response.json()
            variations += [Variation.model_validate(v) for v in batch]
            total = int(response.headers.get("X-WP-Total", len(variations)))
            if not batch or len(variations) >= total:
                return variations
            page += 1

    async def get_order(self, order_id: int) -> Order:
        response = await self._get(f"/orders/{order_id}")
        return Order.model_validate(response.json())

    def add_to_cart_url(self, variation_id: int, quantity: int = 1) -> str:
        """Lien natif WooCommerce : le client clique, l'article arrive dans son panier."""
        return f"{self._site_url}/?add-to-cart={variation_id}&quantity={quantity}"


# ------------------------------------------------------------------ démonstration

async def _demo() -> None:
    
    settings = get_settings()
    setup_logging(settings.log_level, json_logs=False)
    async with StoreClient.from_settings(settings) as store:
        for product in await store.search_products("robe", limit=2):
            variations = await store.get_variations(product.id)
            available = [f"{v.color} {v.size} ({v.stock_quantity})" for v in variations if v.in_stock]
            print(f"{product.id} · {product.name} · {product.price} TND · en stock : {', '.join(available) or 'rupture'}")
        print("Lien panier :", store.add_to_cart_url(1003))
        try:
            await store.get_order(9999)
        except NotFound:
            print("Commande 9999 : introuvable (NotFound)")


if __name__ == "__main__":
    asyncio.run(_demo())