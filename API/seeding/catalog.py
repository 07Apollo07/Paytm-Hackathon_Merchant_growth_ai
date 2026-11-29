"""Sunita's kirana catalog, her distributors, and demand seasonality.

Prices are rupees here; the generator converts to paise. selling = shelf price
(GST-inclusive, at or below MRP). cost = distributor rate. pop = relative demand weight.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Distributor:
    key: str
    name: str
    credit_days: int
    visit_days: tuple[int, ...]   # 0 = Monday
    delivery_hour: int


DISTRIBUTORS: tuple[Distributor, ...] = (
    Distributor("shree", "Shree Traders", credit_days=15, visit_days=(1, 4), delivery_hour=11),
    Distributor("dairy", "Kothrud Dairy Supplies", credit_days=0, visit_days=(0, 1, 2, 3, 4, 5, 6), delivery_hour=6),
    Distributor("bev", "Ganesh Beverages", credit_days=0, visit_days=(0,), delivery_hour=12),
)


@dataclass(frozen=True)
class Item:
    sku: str
    name: str
    category: str
    unit: str
    selling: float
    mrp: float
    cost: float
    gst: int
    pop: float
    dist: str
    case: int                 # distributor pack size
    shelf_life: int           # days
    max_qty: int = 2          # most a customer takes in one bill
    festival_ramp: float = 0  # extra demand multiplier at peak before Diwali
    scheme: str | None = None # e.g. "12+1"


CATALOG: tuple[Item, ...] = (
    # Shree Traders: dry goods
    Item("OIL1L", "Cooking oil, 1 L", "edible_oil", "bottle", 165, 175, 145, 5, 3.0, "shree", 12, 270, festival_ramp=1.5),
    Item("SWEET500", "Sweets box, 500 g", "festival", "box", 280, 300, 230, 5, 0.35, "shree", 12, 60, max_qty=3, festival_ramp=9),
    Item("TOOR1", "Toor dal, 1 kg", "staples", "pack", 150, 160, 128, 0, 2.5, "shree", 10, 365),
    Item("BISFAM", "Biscuits, family pack", "packaged_food", "pack", 40, 40, 32, 18, 4.0, "shree", 12, 180, max_qty=3, scheme="12+1"),
    Item("SUGAR5", "Sugar, 5 kg", "staples", "bag", 235, 250, 205, 5, 0.8, "shree", 4, 730, festival_ramp=1.5),
    Item("SUGAR1", "Sugar, 1 kg", "staples", "pack", 48, 50, 42, 5, 3.0, "shree", 10, 730, festival_ramp=1),
    Item("ATTA5", "Atta, 5 kg", "staples", "bag", 245, 260, 210, 0, 1.5, "shree", 4, 120),
    Item("RICE5", "Rice, 5 kg", "staples", "bag", 340, 360, 290, 0, 0.9, "shree", 4, 365),
    Item("POHA1", "Poha, 1 kg", "staples", "pack", 62, 65, 52, 5, 1.5, "shree", 10, 180),
    Item("BESAN1", "Besan, 1 kg", "staples", "pack", 105, 110, 88, 0, 0.8, "shree", 10, 180, festival_ramp=3),
    Item("TEA250", "Tea, 250 g", "beverages", "pack", 140, 145, 118, 5, 1.5, "shree", 12, 365),
    Item("SALT1", "Salt, 1 kg", "staples", "pack", 28, 28, 22, 0, 1.5, "shree", 20, 730),
    Item("NOODLE", "Instant noodles", "packaged_food", "pack", 14, 14, 12, 18, 6.0, "shree", 48, 240, max_qty=4),
    Item("BISGLU", "Glucose biscuits", "packaged_food", "pack", 5, 5, 4.5, 18, 10.0, "shree", 48, 180, max_qty=4),
    Item("NAMKEEN", "Namkeen, 200 g", "packaged_food", "pack", 55, 55, 45, 12, 2.5, "shree", 24, 120, festival_ramp=2.5),
    Item("CHOC", "Chocolate bar", "confectionery", "pc", 20, 20, 17, 18, 3.0, "shree", 24, 200, max_qty=3),
    Item("DRYFRUIT", "Dry fruits box, 250 g", "festival", "box", 399, 450, 330, 5, 0.12, "shree", 6, 180, festival_ramp=12),
    Item("GHEE500", "Ghee, 500 ml", "dairy_packaged", "pouch", 330, 340, 290, 12, 0.4, "shree", 6, 270, festival_ramp=3),
    Item("DIYA12", "Diya pack (12)", "festival", "pack", 60, 60, 40, 12, 0.03, "shree", 12, 730, festival_ramp=40),
    Item("AGARBATTI", "Agarbatti", "pooja", "pack", 20, 20, 15, 5, 1.5, "shree", 24, 730, festival_ramp=1.5),
    Item("SOAP", "Bath soap", "personal_care", "pc", 38, 40, 30, 18, 2.5, "shree", 24, 700),
    Item("DETERG1", "Detergent, 1 kg", "cleaning", "pack", 115, 120, 95, 18, 1.2, "shree", 12, 700),
    Item("DISHBAR", "Dishwash bar", "cleaning", "pc", 12, 12, 9, 18, 2.5, "shree", 24, 700),
    Item("TPASTE", "Toothpaste", "personal_care", "tube", 99, 105, 85, 18, 1.2, "shree", 12, 700),
    Item("SHAMPOO", "Shampoo sachet", "personal_care", "pc", 2, 2, 1.6, 18, 6.0, "shree", 100, 700, max_qty=5),
    Item("HAIROIL", "Hair oil", "personal_care", "bottle", 90, 95, 75, 18, 0.8, "shree", 12, 730),
    # Ganesh Beverages
    Item("COLD750", "Cold drink, 750 ml", "drinks", "bottle", 40, 40, 34, 28, 2.5, "bev", 24, 180, max_qty=2),
    Item("WATER1L", "Water, 1 L", "drinks", "bottle", 20, 20, 15, 18, 3.0, "bev", 12, 365, max_qty=2),
    # Kothrud Dairy Supplies: perishables, delivered daily
    Item("MILK500", "Milk, 500 ml", "dairy", "packet", 28, 28, 26, 0, 22.0, "dairy", 1, 2, max_qty=3),
    Item("CURD400", "Curd, 400 g", "dairy", "pack", 40, 40, 32, 5, 4.0, "dairy", 1, 4),
    Item("PANEER200", "Paneer, 200 g", "dairy", "pack", 90, 90, 75, 5, 1.5, "dairy", 1, 4, festival_ramp=1),
    Item("BREAD", "Bread", "bakery", "loaf", 45, 45, 38, 0, 6.0, "dairy", 1, 3),
    Item("EGGS6", "Eggs (6)", "eggs", "tray", 42, 42, 36, 0, 4.0, "dairy", 1, 12),
    Item("BUTTER100", "Butter, 100 g", "dairy", "pack", 62, 62, 56, 12, 1.0, "dairy", 1, 60),
)

PERISHABLE_MAX_SHELF = 14  # items at or under this are tracked batch by batch (FIFO, expiry write-off)

# Cooking-oil distributor rate over time: the price rise the bill review catches.
# (days before demo date, rate). The pending bill on the day before the demo is 152.
OIL_RATE_STEPS: tuple[tuple[int, float], ...] = ((10**6, 138), (120, 142), (40, 145))
OIL_PENDING_RATE: float = 152


def month_factor(category: str, d: date) -> float:
    if category == "drinks":
        return {4: 1.6, 5: 1.9, 6: 1.7, 11: 0.7, 12: 0.6, 1: 0.6}.get(d.month, 1.0)
    if category == "dairy" and d.month in (4, 5, 6):
        return 1.1
    return 1.0


def festival_closeness(d: date, diwalis: list[date], window: int = 25) -> float:
    """0..1, rising linearly over `window` days before Diwali; 0 on and after the day."""
    best = 0.0
    for dw in diwalis:
        days_to = (dw - d).days
        if 0 < days_to <= window:
            best = max(best, 1 - days_to / window)
    return best


# ======================================================================= shop-type templates
# Every merchant is simulated from one of these. Grocery is Sunita's catalog above.

EVERY_DAY = (0, 1, 2, 3, 4, 5, 6)

PRODUCE: tuple[Item, ...] = (
    Item("ONION1", "Onion, 1 kg", "vegetables", "kg", 40, 40, 28, 0, 6.0, "mandi", 10, 14, max_qty=3),
    Item("POTATO1", "Potato, 1 kg", "vegetables", "kg", 35, 35, 24, 0, 6.0, "mandi", 10, 14, max_qty=3),
    Item("TOMATO1", "Tomato, 1 kg", "vegetables", "kg", 40, 40, 26, 0, 5.0, "mandi", 10, 5, max_qty=2),
    Item("CHILLI", "Green chilli, 100 g", "vegetables", "pack", 10, 10, 6, 0, 4.0, "mandi", 10, 4),
    Item("CORIANDER", "Coriander bunch", "greens", "bunch", 15, 15, 8, 0, 5.0, "mandi", 10, 2),
    Item("METHI", "Methi bunch", "greens", "bunch", 20, 20, 11, 0, 3.0, "mandi", 10, 2),
    Item("CAULI", "Cauliflower", "vegetables", "pc", 40, 40, 25, 0, 2.0, "mandi", 10, 4),
    Item("CABBAGE", "Cabbage", "vegetables", "pc", 30, 30, 18, 0, 2.0, "mandi", 10, 6),
    Item("LEMON4", "Lemons (4)", "vegetables", "pack", 20, 20, 12, 0, 3.0, "mandi", 10, 7),
    Item("GINGER", "Ginger, 100 g", "vegetables", "pack", 20, 20, 12, 0, 2.0, "mandi", 10, 10),
    Item("GARLIC", "Garlic, 100 g", "vegetables", "pack", 30, 30, 20, 0, 2.0, "mandi", 10, 20),
    Item("BANANA12", "Bananas (12)", "fruits", "dozen", 60, 60, 42, 0, 3.0, "mandi", 5, 4),
    Item("APPLE1", "Apples, 1 kg", "fruits", "kg", 180, 180, 140, 0, 1.0, "mandi", 5, 12, festival_ramp=1),
    Item("POMO1", "Pomegranate, 1 kg", "fruits", "kg", 160, 160, 120, 0, 0.8, "mandi", 5, 12),
    Item("MARIGOLD", "Marigold garland", "flowers", "pc", 50, 50, 30, 0, 0.3, "mandi", 10, 2, festival_ramp=12),
)

FOOD: tuple[Item, ...] = (
    Item("CHAI", "Cutting chai", "beverages", "cup", 12, 12, 4, 5, 10.0, "kitchen", 1, 1, max_qty=3),
    Item("COFFEE", "Filter coffee", "beverages", "cup", 20, 20, 7, 5, 3.0, "kitchen", 1, 1),
    Item("SAMOSA", "Samosa", "snacks", "pc", 15, 15, 6, 5, 5.0, "kitchen", 1, 1, max_qty=4),
    Item("VADAPAV", "Vada pav", "snacks", "pc", 20, 20, 8, 5, 5.0, "kitchen", 1, 1, max_qty=3),
    Item("POHA", "Poha plate", "snacks", "plate", 25, 25, 9, 5, 3.0, "kitchen", 1, 1),
    Item("THALI", "Veg thali", "meals", "plate", 120, 120, 55, 5, 2.0, "kitchen", 1, 1),
    Item("BUNMASKA", "Bun maska", "snacks", "pc", 25, 25, 10, 5, 2.0, "kitchen", 1, 1),
    Item("WATER1", "Water, 1 L", "beverages", "bottle", 20, 20, 15, 18, 3.0, "kitchen", 12, 365),
    Item("BISCUIT", "Biscuit pack", "packaged_food", "pack", 10, 10, 8, 18, 3.0, "kitchen", 24, 180),
    Item("LADDOO", "Laddoo box, 500 g", "sweets", "box", 250, 250, 150, 5, 0.3, "kitchen", 1, 10, festival_ramp=8),
    Item("KAJU", "Kaju katli, 250 g", "sweets", "box", 300, 300, 200, 5, 0.2, "kitchen", 1, 10, festival_ramp=10),
)

PHARMACY: tuple[Item, ...] = (
    Item("PARA500", "Paracetamol 500 mg (strip)", "medicines", "strip", 30, 32, 22, 12, 6.0, "pharma", 10, 730, max_qty=3),
    Item("COUGH100", "Cough syrup, 100 ml", "medicines", "bottle", 110, 115, 80, 12, 3.0, "pharma", 10, 540),
    Item("ANTACID", "Antacid (strip)", "medicines", "strip", 25, 26, 17, 12, 3.0, "pharma", 10, 730),
    Item("ORS", "ORS sachet", "medicines", "sachet", 20, 21, 14, 12, 4.0, "pharma", 20, 730, max_qty=4),
    Item("VITC", "Vitamin C tablets", "wellness", "pack", 60, 65, 42, 18, 2.0, "pharma", 10, 365),
    Item("BANDAGE", "Bandage roll", "first_aid", "pc", 40, 42, 26, 12, 2.0, "pharma", 10, 1095),
    Item("ANTISEPTIC", "Antiseptic liquid, 100 ml", "first_aid", "bottle", 90, 95, 68, 18, 2.0, "pharma", 10, 1095),
    Item("BPTAB", "BP tablets (strip)", "medicines", "strip", 85, 90, 60, 12, 4.0, "pharma", 10, 540, max_qty=3),
    Item("DIATAB", "Diabetes tablets (strip)", "medicines", "strip", 95, 100, 68, 12, 4.0, "pharma", 10, 540, max_qty=3),
    Item("STRIPS25", "Glucose test strips (25)", "devices", "pack", 650, 699, 520, 12, 0.5, "pharma", 5, 365),
    Item("SANITIZER", "Hand sanitizer, 100 ml", "wellness", "bottle", 50, 55, 35, 18, 1.5, "pharma", 10, 730),
    Item("DIAPERS", "Baby diapers (pack)", "baby_care", "pack", 399, 420, 320, 12, 0.8, "fmcg", 6, 1095),
    Item("THERMO", "Thermometer", "devices", "pc", 250, 280, 180, 12, 0.3, "pharma", 5, 1825),
)

ELECTRONICS: tuple[Item, ...] = (
    Item("CHARGER", "Phone charger", "accessories", "pc", 399, 499, 250, 18, 2.0, "electro", 10, 3650),
    Item("USBCABLE", "USB cable", "accessories", "pc", 199, 249, 110, 18, 3.0, "electro", 10, 3650),
    Item("EARPHONES", "Earphones", "accessories", "pc", 499, 599, 320, 18, 1.5, "electro", 10, 3650),
    Item("POWERBANK", "Power bank", "accessories", "pc", 1299, 1499, 950, 18, 0.6, "electro", 5, 3650),
    Item("COVER", "Mobile cover", "accessories", "pc", 249, 299, 120, 18, 2.5, "electro", 10, 3650),
    Item("GUARD", "Screen guard", "accessories", "pc", 149, 199, 60, 18, 2.5, "electro", 20, 3650),
    Item("LED9W", "LED bulb, 9 W", "electricals", "pc", 99, 120, 65, 12, 2.0, "electro", 10, 3650, festival_ramp=2),
    Item("EXTBOARD", "Extension board", "electricals", "pc", 399, 449, 280, 18, 0.8, "electro", 5, 3650),
    Item("AA4", "AA batteries (4)", "electricals", "pack", 80, 90, 58, 18, 2.0, "electro", 10, 1825),
    Item("RECH299", "Recharge voucher ₹299", "recharge", "voucher", 299, 299, 290, 0, 3.0, "electro", 10, 365),
    Item("SERIAL", "Decorative serial lights", "festival", "pc", 299, 349, 180, 18, 0.2, "electro", 10, 3650,
         festival_ramp=15),
)

HARDWARE: tuple[Item, ...] = (
    Item("LED9W", "LED bulb, 9 W", "electricals", "pc", 99, 120, 65, 12, 2.0, "hardware", 10, 3650, festival_ramp=2),
    Item("EXTBOARD", "Extension board", "electricals", "pc", 399, 449, 280, 18, 0.8, "hardware", 5, 3650),
    Item("TAPE", "Insulation tape", "electricals", "pc", 30, 35, 18, 18, 3.0, "hardware", 20, 1825),
    Item("SCREWS", "Screws (pack)", "fasteners", "pack", 40, 45, 24, 18, 2.0, "hardware", 20, 3650),
    Item("PAINT1L", "Wall paint, 1 L", "paint", "can", 450, 499, 360, 18, 0.6, "hardware", 6, 730, festival_ramp=3),
    Item("BRUSH", "Paint brush", "paint", "pc", 60, 70, 38, 18, 0.8, "hardware", 10, 3650, festival_ramp=2),
    Item("PIPEFIT", "PVC pipe fitting", "plumbing", "pc", 45, 50, 28, 18, 2.0, "hardware", 20, 3650),
    Item("PADLOCK", "Padlock", "security", "pc", 250, 280, 170, 18, 0.8, "hardware", 6, 3650),
    Item("ADHESIVE", "Adhesive tube", "fasteners", "pc", 60, 65, 42, 18, 1.5, "hardware", 10, 730),
    Item("WIRE10", "Copper wire, 10 m", "electricals", "roll", 350, 399, 280, 18, 0.6, "hardware", 5, 3650),
    Item("SWITCH", "Switch", "electricals", "pc", 45, 50, 28, 18, 2.0, "hardware", 20, 3650),
)

APPAREL: tuple[Item, ...] = (
    Item("TSHIRT", "T-shirt", "menswear", "pc", 399, 499, 240, 5, 2.0, "textile", 10, 3650, festival_ramp=2),
    Item("KURTA", "Kurta", "ethnic", "pc", 799, 999, 480, 5, 1.0, "textile", 6, 3650, festival_ramp=4),
    Item("JEANS", "Jeans", "menswear", "pc", 999, 1299, 620, 12, 1.0, "textile", 6, 3650, festival_ramp=2),
    Item("SAREE", "Saree", "ethnic", "pc", 1499, 1899, 950, 5, 0.5, "textile", 4, 3650, festival_ramp=5),
    Item("SOCKS3", "Socks (3 pairs)", "basics", "pack", 199, 249, 110, 5, 2.0, "textile", 12, 3650),
    Item("KIDSSET", "Kids wear set", "kidswear", "set", 599, 699, 360, 5, 1.0, "textile", 6, 3650, festival_ramp=4),
    Item("DUPATTA", "Dupatta", "ethnic", "pc", 299, 349, 170, 5, 1.0, "textile", 10, 3650, festival_ramp=3),
    Item("HANKY6", "Handkerchiefs (6)", "basics", "pack", 149, 179, 80, 5, 1.5, "textile", 12, 3650),
)

_DAIRY_CATEGORIES = {"dairy", "bakery", "eggs", "dairy_packaged", "packaged_food", "confectionery", "drinks",
                     "festival"}

DISTRIBUTOR_TYPES: dict[str, Distributor] = {d.key: d for d in DISTRIBUTORS} | {
    "mandi": Distributor("mandi", "Mandi trader", credit_days=0, visit_days=EVERY_DAY, delivery_hour=6),
    "kitchen": Distributor("kitchen", "Daily kitchen supplies", credit_days=0, visit_days=EVERY_DAY, delivery_hour=6),
    "pharma": Distributor("pharma", "Pharma distributor", credit_days=30, visit_days=(0, 3), delivery_hour=11),
    "fmcg": Distributor("fmcg", "FMCG distributor", credit_days=15, visit_days=(2,), delivery_hour=12),
    "electro": Distributor("electro", "Electronics wholesaler", credit_days=15, visit_days=(2,), delivery_hour=12),
    "hardware": Distributor("hardware", "Hardware wholesaler", credit_days=15, visit_days=(1,), delivery_hour=12),
    "textile": Distributor("textile", "Textile wholesaler", credit_days=30, visit_days=(0,), delivery_hour=12),
}

# Names given to each distributor type; the first one is used for Sunita (the demo story).
DISTRIBUTOR_NAMES: dict[str, tuple[str, ...]] = {
    "shree": ("Shree Traders", "Mahalaxmi Wholesale", "Om Sai Distributors", "Balaji Agencies", "Ganesh Trading Co."),
    "dairy": ("Kothrud Dairy Supplies", "Gokul Dairy Agency", "Krishna Milk Centre"),
    "bev": ("Ganesh Beverages", "Sai Cold Drinks Agency"),
    "mandi": ("Gultekdi Mandi Trader", "Hadapsar Mandi Trader", "Market Yard Trader"),
    "kitchen": ("Daily Kitchen Supplies", "Annapurna Food Supplies"),
    "pharma": ("Pune Pharma Distributors", "Medisure Agencies"),
    "fmcg": ("Om Sai Distributors", "Balaji Agencies"),
    "electro": ("Lamington Electronics Wholesale", "Pune Electronics Wholesale"),
    "hardware": ("Budhwar Peth Hardware Wholesale", "Shivaji Hardware Mart"),
    "textile": ("Laxmi Road Textiles", "Surat Fabric House"),
}

TEMPLATES: dict[str, tuple[Item, ...]] = {
    "grocery": CATALOG,
    "dairy": tuple(i for i in CATALOG if i.category in _DAIRY_CATEGORIES),
    "produce": PRODUCE,
    "food": FOOD,
    "pharmacy": PHARMACY,
    "electronics": ELECTRONICS,
    "hardware": HARDWARE,
    "apparel": APPAREL,
}

CATEGORY_TEMPLATE: dict[str, str] = {
    "kirana": "grocery", "general_store": "grocery", "supermarket": "grocery", "grocery_online": "grocery",
    "dairy": "dairy", "bakery": "dairy",
    "vegetables": "produce", "fruits": "produce", "flowers": "produce",
    "tea_stall": "food", "pan_shop": "food", "cloud_kitchen": "food", "sweets": "food",
    "medical": "pharmacy", "electronics": "electronics", "hardware": "hardware", "apparel": "apparel",
}
