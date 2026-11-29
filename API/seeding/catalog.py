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
