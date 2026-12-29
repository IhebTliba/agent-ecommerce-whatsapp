"""Génère un catalogue fictif de vêtements et quelques commandes, au format de l'API WooCommerce."""
import json
import random
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)  # le même catalogue à chaque exécution : des évaluations comparables
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Famille -> articles, synonymes en darija (à compléter), fourchette de prix en dinars
FAMILIES = {
    "Robes":     {"items": ["Robe midi", "Robe longue", "Robe chemise", "Robe portefeuille"],
                  "darija": ["roba"], "price": (89, 199)},
    "Chemises":  {"items": ["Chemise", "Blouse", "Surchemise", "Chemise à col mao"],
                  "darija": ["qmija"], "price": (59, 129)},
    "Pantalons": {"items": ["Pantalon large", "Jean droit", "Pantalon cargo", "Pantalon à pinces"],
                  "darija": ["sarwal"], "price": (69, 149)},
    "Pulls":     {"items": ["Pull col rond", "Gilet", "Pull col roulé", "Cardigan long"],
                  "darija": ["triko"], "price": (79, 169)},
    "Vestes":    {"items": ["Veste en jean", "Blazer", "Trench", "Doudoune légère"],
                  "darija": ["jakta"], "price": (129, 299)},
    "T-shirts":  {"items": ["T-shirt basique", "T-shirt imprimé", "Débardeur", "Polo"],
                  "darija": ["tishirt"], "price": (29, 69)},
}
MATERIALS = ["coton", "lin", "viscose", "laine mérinos", "denim", "coton bio", "polyester recyclé"]
CUTS = ["droite", "ample", "ajustée", "oversize", "fluide"]
OCCASIONS = ["le bureau", "le week-end", "les soirées", "l'été", "la mi-saison"]
COLORS = ["Noir", "Blanc", "Bleu marine", "Rouge", "Beige", "Vert olive", "Rose poudré", "Gris chiné"]
SIZES = ["XS", "S", "M", "L", "XL"]
STOCK_CHOICES = [0, 0, 1, 2, 3, 5, 8, 12]  # environ 25 % de ruptures, comme dans la réalité


def slugify(text: str) -> str:
    """'Robe midi en lin' -> 'robe-midi-en-lin' (pour les adresses des produits)."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def money(value: float) -> str:
    return f"{value:.3f}"  # le dinar tunisien a 3 décimales


def build_products() -> list[dict]:
    products, names = [], set()
    product_id, variation_id = 101, 1001
    for category_id, (category, family) in enumerate(FAMILIES.items(), start=1):
        for item in family["items"]:
            for _ in range(2):  # deux modèles par article
                while True:
                    material, cut = random.choice(MATERIALS), random.choice(CUTS)
                    name = f"{item} {cut} en {material}"
                    if name not in names:
                        names.add(name)
                        break
                low, high = family["price"]
                regular = float(random.randrange(low, high + 1, 10))
                on_sale = random.random() < 0.15
                price = round(regular * 0.7) if on_sale else regular
                colors = random.sample(COLORS, k=random.choice([2, 3]))
                sizes = SIZES if category in ("Robes", "Chemises", "T-shirts") else SIZES[1:]

                variations = []
                for color in colors:
                    for size in sizes:
                        stock = random.choice(STOCK_CHOICES)
                        variations.append({
                            "id": variation_id,
                            "sku": f"{product_id}-{slugify(color)[:3].upper()}-{size}",
                            "price": money(price),
                            "regular_price": money(regular),
                            "sale_price": money(price) if on_sale else "",
                            "stock_quantity": stock,
                            "stock_status": "instock" if stock else "outofstock",
                            "attributes": [{"name": "Couleur", "option": color},
                                           {"name": "Taille", "option": size}],
                        })
                        variation_id += 1

                slug = slugify(name)
                products.append({
                    "id": product_id,
                    "name": name,
                    "slug": slug,
                    "permalink": f"https://boutique-demo.tn/produit/{slug}/",
                    "type": "variable",
                    "status": "publish",
                    "description": (f"{item} en {material}, coupe {cut}. "
                                    f"Idéale pour {random.choice(OCCASIONS)}."),
                    "categories": [{"id": category_id, "name": category}],
                    "tags": [{"name": word} for word in family["darija"]],
                    "attributes": [{"name": "Couleur", "options": colors},
                                   {"name": "Taille", "options": sizes}],
                    "price": money(price),
                    "regular_price": money(regular),
                    "sale_price": money(price) if on_sale else "",
                    "on_sale": on_sale,
                    "variations": variations,
                })
                product_id += 1
    return products


def build_orders(products: list[dict]) -> list[dict]:
    statuses = ["processing", "on-hold", "completed", "completed", "cancelled"]
    start = datetime(2026, 12, 1, 10, 0)
    orders = []
    for i in range(10):
        product = random.choice(products)
        variation = random.choice(product["variations"])
        orders.append({
            "id": 5001 + i,
            "number": str(5001 + i),
            "status": random.choice(statuses),
            "date_created": (start + timedelta(days=2 * i, hours=i)).isoformat(),
            "currency": "TND",
            "total": variation["price"],
            "billing": {"first_name": f"Client{i + 1}",
                        "phone": f"+2162{random.randint(1_000_000, 9_999_999)}",
                        "email": f"client{i + 1}@example.com"},
            "line_items": [{"product_id": product["id"], "variation_id": variation["id"],
                            "name": product["name"], "quantity": 1, "total": variation["price"]}],
        })
    return orders


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    products = build_products()
    orders = build_orders(products)
    for filename, content in (("catalog.json", products), ("orders.json", orders)):
        (DATA_DIR / filename).write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    nb_variations = sum(len(p["variations"]) for p in products)
    print(f"{len(products)} produits, {nb_variations} variations, {len(orders)} commandes -> {DATA_DIR}")


if __name__ == "__main__":
    main()