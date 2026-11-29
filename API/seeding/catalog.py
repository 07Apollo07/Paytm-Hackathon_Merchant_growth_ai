"""Product catalog with categories, GST slabs, and seasonal trend multipliers.

Catalog is deliberately Indian-kirana-skewed: packaged food, staples, cleaning,
personal care, fresh, drinks, and festival items.  Each product has MRP, cost,
supplier, threshold, and optional expiry_days (GS1 DataMatrix only — plain EAN-13
has no expiry encoded).
"""

from __future__ import annotations

from typing import Final

# GST rate by category key
GST_RATES: Final[dict[str, float]] = {
    "packaged_food": 0.05,
    "staples": 0.00,
    "cleaning": 0.18,
    "personal_care": 0.18,
    "fresh": 0.00,
    "drinks": 0.12,
    "festival": 0.05,
    "confectionery": 0.18,
    "water": 0.12,
    "soap": 0.18,
    "detergent": 0.18,
    "edible_oil": 0.05,
    "branded_staples": 0.05,
    "oral_care": 0.18,
    "dairy": 0.05,
    "bakery": 0.18,
    "personal_hygiene": 0.18,
    "baby_care": 0.12,
    "pet_care": 0.18,
    "electronics_accessories": 0.18,
    "mobile_recharge": 0.00,
    "stationery": 0.18,
    "ice_cream": 0.18,
    "frozen_food": 0.18,
}

# Seasonal trend multipliers by (month, category)
# Higher = more demand that month for that category
SEASONAL_MULTIPLIERS: Final[dict[tuple[int, str], float]] = {
    # October-November: Diwali festival boost
    (10, "festival"): 3.5,
    (10, "sweets"): 3.0,
    (10, "electronics_accessories"): 1.4,
    (10, "packaged_food"): 1.3,
    (11, "festival"): 3.0,
    (11, "packaged_food"): 1.4,
    (11, "drinks"): 0.7,  # cold drinks dip in winter
    (11, "bakery"): 1.3,
    # December-January: winter
    (12, "fresh"): 0.8,
    (12, "drinks"): 0.6,
    (1, "fresh"): 0.8,
    (1, "packaged_food"): 1.1,
    # March-April: Holi + summer start
    (3, "festival"): 2.0,
    (3, "confectionery"): 1.5,
    (4, "drinks"): 1.6,
    (4, "confectionery"): 1.3,
    (4, "ice_cream"): 2.0,
    (4, "frozen_food"): 1.2,
    (4, "stationery"): 1.4,
    # May-June: peak summer
    (5, "drinks"): 2.2,
    (5, "confectionery"): 1.5,
    (5, "ice_cream"): 3.0,
    (5, "frozen_food"): 1.4,
    (6, "drinks"): 2.0,
    (6, "ice_cream"): 2.8,
    (6, "fresh"): 0.9,
    (6, "stationery"): 1.5,
    # July-August: monsoon
    (7, "fresh"): 1.1,
    (7, "cleaning"): 1.3,
    (7, "frozen_food"): 1.1,
    (8, "cleaning"): 1.3,
    # September: pre-festival build
    (9, "festival"): 1.5,
    (9, "packaged_food"): 1.2,
    (9, "electronics_accessories"): 1.2,
}

# Weekday factors (Mon=0 ... Sun=6) — weekends sell more
WEEKDAY_FACTOR: Final[list[float]] = [0.86, 0.88, 0.92, 0.95, 1.05, 1.22, 1.12]


def product(
    pid: int,
    name: str,
    name_hi: str | None,
    aliases: list[str],
    category: str,
    hsn: str,
    mrp: float,
    cost: float,
    unit: str = "pc",
    threshold: int = 5,
    stock: int = 10,
    supplier: int = 1,
    tags: list[str] | None = None,
    pop: float = 1.0,
    mode: str = "unit",
    base: str = "pc",
    loose: float | None = None,
    pack_size: int | None = None,
    parent: int | None = None,
    expiry_days: int | None = None,
) -> dict:
    return {
        "id": pid,
        "name": name,
        "name_hi": name_hi,
        "aliases": aliases or [],
        "category": category,
        "hsn": hsn,
        "gst_rate": GST_RATES.get(category, 0.12),
        "mrp": mrp,
        "cost": cost,
        "unit": unit,
        "threshold": threshold,
        "stock": stock,
        "supplier": supplier,
        "tags": tags or [],
        "pop": pop,
        "mode": mode,
        "base": base,
        "loose": loose,
        "pack_size": pack_size,
        "parent": parent,
        "expiry_days": expiry_days,
    }


def catalog() -> list[dict]:
    """~100 kirana products across ~10 categories with seasonal tags and expiry hints."""
    return [
        # --- Packaged food ---
        product(1, "Maggi Noodles", None, ["maggi", "noodles", "instant noodles"], "packaged_food", "1902", 12.0, 11.0,
                unit="packet", threshold=5, stock=12, supplier=1, pop=8.0, expiry_days=240),
        product(24, "Tata Tea Gold 250g", None, ["tea", "chai patti"], "packaged_food", "0902", 140.0, 125.0,
                unit="jar", threshold=4, stock=14, supplier=1, pop=4.0, expiry_days=300),
        product(25, "Bournvita 500g", None, ["bournvita", "health drink"], "packaged_food", "1901", 190.0, 175.0,
                unit="jar", threshold=3, stock=6, supplier=1, pop=0.4, expiry_days=180),
        product(26, "Haldi 100g", None, ["turmeric", "haldi"], "packaged_food", "0910", 40.0, 34.0,
                unit="packet", threshold=4, stock=15, supplier=1, pop=2.0, expiry_days=400),
        product(35, "Haldiram Bhujia 200g", None, ["bhujia", "namkeen"], "packaged_food", "2106", 55.0, 48.0,
                unit="packet", threshold=4, stock=12, supplier=1, pop=3.0, expiry_days=120),
        product(40, "Dairy Milk 25g", None, ["chocolate", "cadbury"], "packaged_food", "1806", 20.0, 17.5,
                unit="pc", threshold=8, stock=24, supplier=1, pop=3.0, expiry_days=200),
        product(41, "Sunfeast Marie Light", None, ["biscuit", "marie"], "packaged_food", "1905", 10.0, 8.5,
                unit="packet", threshold=8, stock=20, supplier=1, pop=5.0, expiry_days=150),
        product(42, "Parle-G Biscuit", None, ["parle-g", "glucose biscuit"], "packaged_food", "1905", 5.0, 4.0,
                unit="packet", threshold=20, stock=50, supplier=1, pop=8.0, expiry_days=180),
        product(43, "Tata Salt 1kg", None, ["salt", "iodised salt"], "packaged_food", "2501", 22.0, 19.0,
                unit="packet", threshold=5, stock=15, supplier=3, pop=5.0, expiry_days=730),
        product(44, "Kissan Jam 500g", None, ["jam", "fruit jam"], "packaged_food", "2007", 120.0, 105.0,
                unit="bottle", threshold=3, stock=6, supplier=1, pop=1.0, expiry_days=365),
        # --- Staples ---
        product(11, "Cheeni (Sugar)", None, ["sugar", "cheeni"], "staples", "1701", 44.0, 40.0,
                unit="kg", threshold=10, stock=35, supplier=3, pop=5.0, mode="loose", base="kg", loose=44.0),
        product(12, "Chawal (Rice)", None, ["rice", "chawal"], "staples", "1006", 62.0, 55.0,
                unit="kg", threshold=10, stock=60, supplier=3, pop=3.0, mode="loose", base="kg", loose=62.0),
        product(13, "Dal (Toor)", None, ["dal", "toor dal"], "staples", "0713", 140.0, 128.0,
                unit="kg", threshold=5, stock=22, supplier=3, pop=3.0, mode="loose", base="kg", loose=140.0),
        product(14, "Atta (Loose)", None, ["atta", "wheat flour"], "staples", "1101", 40.0, 36.0,
                unit="kg", threshold=15, stock=80, supplier=3, pop=4.0, mode="loose", base="kg", loose=40.0),
        product(34, "Besan", None, ["gram flour", "besan"], "staples", "1106", 80.0, 70.0,
                unit="kg", threshold=3, stock=9, supplier=3, pop=1.0, mode="loose", base="kg", loose=80.0),
        product(45, "Moong Dal", None, ["moong dal", "yellow lentil"], "staples", "0713", 110.0, 100.0,
                unit="kg", threshold=4, stock=12, supplier=3, pop=2.0, mode="loose", base="kg", loose=110.0),
        product(46, "Rava (Suji)", None, ["suji", "semolina"], "staples", "1902", 35.0, 30.0,
                unit="kg", threshold=3, stock=8, supplier=3, pop=1.5, mode="loose", base="kg", loose=35.0),
        product(47, "Poha", None, ["flattened rice", "poha"], "staples", "1904", 30.0, 26.0,
                unit="kg", threshold=4, stock=10, supplier=3, pop=2.0, mode="loose", base="kg", loose=30.0),
        # --- Cleaning ---
        product(3, "Surf Excel", None, ["surf", "detergent"], "cleaning", "3402", 45.0, 42.0,
                unit="packet", threshold=5, stock=15, supplier=1, pop=4.0, expiry_days=600),
        product(8, "Vim Bar", None, ["vim bar", "dishwash"], "cleaning", "3401", 15.0, 12.5,
                unit="bar", threshold=5, stock=4, supplier=1, pop=3.0, expiry_days=700),
        product(48, "Harpic", None, ["toilet cleaner", "harpic"], "cleaning", "3402", 65.0, 58.0,
                unit="bottle", threshold=3, stock=8, supplier=1, pop=2.0, expiry_days=900),
        product(49, "Lizol Floor Cleaner", None, ["floor cleaner", "lizol"], "cleaning", "3402", 120.0, 105.0,
                unit="bottle", threshold=2, stock=6, supplier=1, pop=1.0, expiry_days=700),
        # --- Personal care ---
        product(5, "Colgate", None, ["toothpaste", "colgate"], "personal_care", "3306", 45.0, 41.0,
                unit="tube", threshold=4, stock=12, supplier=1, pop=4.0, expiry_days=700),
        product(29, "Lux Soap", None, ["bath soap", "lux"], "personal_care", "3401", 38.0, 33.0,
                unit="pc", threshold=4, stock=10, supplier=1, pop=2.0, expiry_days=700),
        product(50, "Santoor Soap", None, ["sandal soap", "santoor"], "personal_care", "3401", 35.0, 30.0,
                unit="pc", threshold=4, stock=8, supplier=1, pop=2.0, expiry_days=700),
        product(51, "Hair Oil", None, ["coconut oil", "hair oil"], "personal_care", "3305", 90.0, 80.0,
                unit="bottle", threshold=3, stock=6, supplier=1, pop=2.0, expiry_days=730),
        # --- Fresh ---
        product(16, "Ande (Eggs)", None, ["eggs", "ande"], "fresh", "0407", 7.0, 5.8,
                unit="pc", threshold=30, stock=90, supplier=2, pop=6.0, expiry_days=12),
        product(17, "Doodh (Milk)", None, ["milk", "doodh"], "fresh", "0401", 30.0, 28.0,
                unit="litre", threshold=10, stock=40, supplier=2, pop=8.0, expiry_days=2),
        product(18, "Paneer", None, ["cottage cheese", "paneer"], "fresh", "0406", 380.0, 340.0,
                unit="kg", threshold=2, stock=4, supplier=2, pop=1.5, mode="loose", base="kg", loose=380.0, expiry_days=4),
        product(19, "Bread", None, ["loaf", "bread"], "fresh", "1905", 45.0, 40.0,
                unit="loaf", threshold=5, stock=12, supplier=2, pop=5.0, expiry_days=3),
        product(31, "Dahi 400g", None, ["curd", "dahi"], "fresh", "0403", 40.0, 35.0,
                unit="packet", threshold=5, stock=10, supplier=2, pop=3.0, expiry_days=5),
        product(52, "Amul Butter", None, ["butter", "amul butter"], "fresh", "0405", 55.0, 48.0,
                unit="pack", threshold=3, stock=8, supplier=2, pop=2.0, expiry_days=30),
        product(53, "Vegetables", None, ["sabzi", "vegetables"], "fresh", "0709", 40.0, 30.0,
                unit="kg", threshold=5, stock=20, supplier=2, pop=4.0, mode="loose", base="kg", loose=40.0, expiry_days=7),
        # --- Drinks ---
        product(32, "Thums Up 750ml", None, ["cold drink", "thums up"], "drinks", "2202", 40.0, 35.0,
                unit="bottle", threshold=6, stock=18, supplier=1, pop=3.0),
        product(33, "Bisleri 1L", None, ["water", "bisleri"], "water", "2201", 20.0, 16.0,
                unit="bottle", threshold=8, stock=30, supplier=1, pop=4.0),
        product(54, "Coca Cola 600ml", None, ["coke", "cola"], "drinks", "2202", 35.0, 30.0,
                unit="bottle", threshold=5, stock=15, supplier=1, pop=3.0),
        product(55, "Maaza 600ml", None, ["mango drink", "maaza"], "drinks", "2202", 35.0, 30.0,
                unit="bottle", threshold=5, stock=12, supplier=1, pop=2.0),
        # --- Confectionery ---
        product(27, "Toffee", None, ["candy", "toffee"], "confectionery", "1704", 1.0, 0.8,
                unit="pc", threshold=50, stock=300, supplier=1, pop=10.0),
        product(56, "Cadbury Eclairs", None, ["eclairs", "chocolate candy"], "confectionery", "1704", 2.0, 1.5,
                unit="pc", threshold=50, stock=100, supplier=1, pop=6.0, expiry_days=200),
        product(57, "Mango Bite", None, ["mango bite", "candy"], "confectionery", "1704", 2.0, 1.5,
                unit="pc", threshold=50, stock=100, supplier=1, pop=5.0, expiry_days=200),
        # --- Festival ---
        product(20, "Amul Ghee 500ml", None, ["ghee"], "festival", "0405", 340.0, 305.0,
                unit="pouch", threshold=2, stock=3, supplier=4, pop=0.1, expiry_days=300),
        product(21, "Dry Fruits Box 250g", None, ["dry fruits", "mewa"], "festival", "0802", 420.0, 370.0,
                unit="box", threshold=3, stock=9, supplier=4, pop=0.05, expiry_days=180),
        product(22, "Diya Pack (12)", None, ["diya", "deepak"], "festival", "6912", 60.0, 45.0,
                unit="pack", threshold=5, stock=30, supplier=4, pop=0.03, expiry_days=730),
        product(23, "Mithai Box 500g", None, ["sweets", "mithai"], "festival", "2106", 350.0, 300.0,
                unit="box", threshold=3, stock=10, supplier=4, pop=0.05, expiry_days=7),
        product(37, "Agarbatti", None, ["incense", "pooja"], "festival", "3307", 20.0, 16.0,
                unit="packet", threshold=5, stock=25, supplier=4, pop=1.0),
        product(38, "Matchbox", None, ["matchbox", "maachis"], "festival", "3605", 2.0, 1.5,
                unit="pc", threshold=20, stock=60, supplier=4, pop=4.0),
        product(58, "Diwali Crackers", None, ["crackers", "fireworks"], "festival", "3604", 150.0, 120.0,
                unit="pack", threshold=2, stock=5, supplier=4, pop=0.02, expiry_days=730),
        product(59, "Rangoli Powder", None, ["rangoli", "colors"], "festival", "3213", 40.0, 30.0,
                unit="box", threshold=3, stock=8, supplier=4, pop=0.02, expiry_days=730),
        # --- Dairy ---
        product(60, "Amul Chocolate 1L", None, ["chocolate milk", "milkshake"], "dairy", "0401", 45.0, 38.0,
                unit="bottle", threshold=4, stock=8, supplier=2, pop=2.0, expiry_days=4),
        product(61, "Curd 250g", None, ["curd", "dahi small"], "dairy", "0403", 25.0, 21.0,
                unit="cup", threshold=5, stock=12, supplier=2, pop=3.0, expiry_days=6),
        product(62, "Lassi 400ml", None, ["lassi", "buttermilk"], "dairy", "0401", 30.0, 25.0,
                unit="cup", threshold=4, stock=10, supplier=2, pop=2.0, expiry_days=2),
        # --- Bakery ---
        product(63, "Cake 500g", None, ["birthday cake", "cream cake"], "bakery", "1905", 250.0, 210.0,
                unit="pc", threshold=2, stock=3, supplier=2, pop=0.5, expiry_days=2),
        product(64, "Patty", None, ["vegetable patty", "puff"], "bakery", "1905", 25.0, 20.0,
                unit="pc", threshold=5, stock=15, supplier=2, pop=3.0, expiry_days=1),
        product(65, "Bun", None, ["burger bun", "dinner bun"], "bakery", "1905", 10.0, 8.0,
                unit="pc", threshold=10, stock=30, supplier=2, pop=3.0, expiry_days=3),
        product(66, "Rusk", None, [" rusk", "toast biscuit"], "bakery", "1905", 40.0, 33.0,
                unit="packet", threshold=3, stock=6, supplier=2, pop=1.0, expiry_days=90),
        # --- Personal hygiene ---
        product(67, "Shampoo Sachet", None, ["shampoo", "sachet"], "personal_hygiene", "3305", 5.0, 4.0,
                unit="pc", threshold=20, stock=50, supplier=1, pop=6.0, expiry_days=700),
        product(68, "Toothbrush", None, ["brush", "toothbrush"], "personal_hygiene", "9603", 25.0, 20.0,
                unit="pc", threshold=5, stock=10, supplier=1, pop=2.0, expiry_days=730),
        product(69, "Sanitary Pad", None, ["pad", "whisper"], "personal_hygiene", "9619", 45.0, 38.0,
                unit="pack", threshold=5, stock=8, supplier=1, pop=2.0, expiry_days=730),
        product(70, "Razor", None, ["blade", "razor"], "personal_hygiene", "8212", 15.0, 12.0,
                unit="pc", threshold=5, stock=10, supplier=1, pop=1.0, expiry_days=730),
        # --- Baby care ---
        product(71, "Diaper Pack", None, ["diaper", "pampers"], "baby_care", "6405", 400.0, 340.0,
                unit="pack", threshold=2, stock=4, supplier=4, pop=1.0, expiry_days=730),
        product(72, "Baby Soap", None, ["baby soap", "santoor baby"], "baby_care", "3401", 55.0, 48.0,
                unit="pc", threshold=3, stock=5, supplier=1, pop=1.0, expiry_days=700),
        product(73, "Baby Powder", None, ["talcum powder", "baby powder"], "baby_care", "3304", 70.0, 60.0,
                unit="bottle", threshold=3, stock=6, supplier=1, pop=1.0, expiry_days=730),
        product(74, "Baby Milk Powder", None, ["formula", "lactogen"], "baby_care", "1901", 320.0, 280.0,
                unit="tin", threshold=1, stock=3, supplier=4, pop=0.3, expiry_days=730),
        # --- Pet care ---
        product(75, "Dog Food 1kg", None, ["pedigree", "dog food"], "pet_care", "2309", 250.0, 210.0,
                unit="bag", threshold=2, stock=5, supplier=4, pop=0.5, expiry_days=365),
        product(76, "Cat Litter", None, ["litter", "cat sand"], "pet_care", "2505", 180.0, 150.0,
                unit="pack", threshold=2, stock=4, supplier=4, pop=0.3, expiry_days=730),
        product(77, "Dog Biscuit", None, ["dog treat", "pet biscuit"], "pet_care", "1905", 40.0, 33.0,
                unit="pack", threshold=3, stock=6, supplier=4, pop=0.8, expiry_days=180),
        # --- Electronics accessories ---
        product(78, "Charging Cable", None, ["usb cable", "charger cable"], "electronics_accessories", "8544", 150.0, 110.0,
                unit="pc", threshold=3, stock=5, supplier=5, pop=1.5, expiry_days=730),
        product(79, "Power Bank", None, ["powerbank", "portable charger"], "electronics_accessories", "8507", 1200.0, 950.0,
                unit="pc", threshold=1, stock=3, supplier=5, pop=0.3, expiry_days=730),
        product(80, "Earphones", None, ["earphone", "headset"], "electronics_accessories", "8518", 300.0, 230.0,
                unit="pc", threshold=2, stock=4, supplier=5, pop=0.8, expiry_days=730),
        product(81, "AA Battery (4)", None, ["battery", "aa battery"], "electronics_accessories", "8506", 40.0, 32.0,
                unit="pack", threshold=5, stock=10, supplier=5, pop=3.0, expiry_days=730),
        # --- Mobile recharge ---
        product(82, "Jio Recharge ₹100", None, ["recharge", "jio topup"], "mobile_recharge", "9984", 100.0, 95.0,
                unit="voucher", threshold=10, stock=50, supplier=5, pop=8.0, expiry_days=365),
        product(83, "Airtel Recharge ₹100", None, ["airtel topup", "recharge"], "mobile_recharge", "9984", 100.0, 95.0,
                unit="voucher", threshold=10, stock=50, supplier=5, pop=7.0, expiry_days=365),
        product(84, "Vi Recharge ₹100", None, ["vodafone idea", "vi topup"], "mobile_recharge", "9984", 100.0, 95.0,
                unit="voucher", threshold=10, stock=30, supplier=5, pop=3.0, expiry_days=365),
        # --- Stationery ---
        product(85, "Notebook", None, ["register", "notebook"], "stationery", "4820", 40.0, 33.0,
                unit="pc", threshold=5, stock=10, supplier=5, pop=3.0, expiry_days=730),
        product(86, "Pen", None, ["ball pen", "ink pen"], "stationery", "9608", 10.0, 7.0,
                unit="pc", threshold=10, stock=20, supplier=5, pop=5.0, expiry_days=730),
        product(87, "Pencil", None, ["pencil", "stationery"], "stationery", "9608", 5.0, 3.5,
                unit="pc", threshold=10, stock=30, supplier=5, pop=4.0, expiry_days=730),
        product(88, "Geometry Box", None, ["math box", "geometry box"], "stationery", "9017", 80.0, 65.0,
                unit="box", threshold=2, stock=4, supplier=5, pop=0.5, expiry_days=730),
        # --- Ice cream ---
        product(89, "Cornetto", None, ["ice cream", "cone"], "ice_cream", "2105", 35.0, 28.0,
                unit="pc", threshold=5, stock=15, supplier=2, pop=2.0, expiry_days=180),
        product(90, "Kulfi", None, ["matka kulfi", "desi ice cream"], "ice_cream", "2105", 20.0, 16.0,
                unit="pc", threshold=5, stock=10, supplier=2, pop=2.0, expiry_days=180),
        # --- Frozen food ---
        product(91, "Frozen Peas 500g", None, ["matar", "frozen peas"], "frozen_food", "0710", 60.0, 50.0,
                unit="pack", threshold=3, stock=8, supplier=2, pop=1.0, expiry_days=365),
        product(92, "Frozen Fries", None, ["french fries", "frozen potato"], "frozen_food", "0701", 80.0, 65.0,
                unit="pack", threshold=3, stock=8, supplier=2, pop=1.5, expiry_days=365),
        product(93, "Frozen Nuggets", None, ["chicken nuggets", "frozen snack"], "frozen_food", "1602", 120.0, 95.0,
                unit="pack", threshold=2, stock=4, supplier=2, pop=1.0, expiry_days=365),
    ]


def seasonal_factor(month: int, category: str) -> float:
    """Multiplier for demand in a given month for a category (default 1.0)."""
    return SEASONAL_MULTIPLIERS.get((month, category), 1.0)


__all__ = ["catalog", "seasonal_factor", "WEEKDAY_FACTOR", "product", "GST_RATES"]