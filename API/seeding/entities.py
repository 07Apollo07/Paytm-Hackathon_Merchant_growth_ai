"""Merchants, shops, and customers with demographics + spending patterns.

Generates realistic local custom-customer personas used across shop entities
(e.g., students, factory workers, auto-rickshaw drivers).  Each has a weekday
profile and a seasonal demand tilt.
"""

from __future__ import annotations
from dataclasses import dataclass
import random
from typing import Final


@dataclass
class ShopProfile:
    """One merchant shop entity."""
    id: str
    name: str
    phone: str
    city: str
    state: str
    pincode: str
    gstin: str | None
    paytm_mid: str | None
    category: str           # kirana/general_store
    language: str
    demo_mode: bool
    lat: float
    lng: float
    customer_tilt: dict[str, float]   # segment -> preference weight
    category_tilt: dict[str, float]   # category -> demand multiplier (default 1.0)


@dataclass
class CustomerPersona:
    """One repeating customer who shops at a shop."""
    id: str
    name: str
    phone: str
    segment: str            # student / worker / driver / family / senior
    age: int
    avg_ticket: float       # typical spend per visit (INR)
    visit_prob: float       # per-day visit probability per shop
    dow_bias: dict[int, float]        # weekday -> multiplier
    seasonal_tilt: dict[int, dict[str, float]]  # month -> {category: mult}
    preferred_shop: str | None
    loyalty: int            # 1-10


def demo_shops(rng: random.Random) -> list[ShopProfile]:
    """Seed shops: Sunita + Raju from the build plan, plus 2 more generic ones."""
    return [
        ShopProfile(
            id="sunita-001",
            name="Sunita Kirana",
            phone="919810000001",
            city="Delhi", state="Delhi", pincode="110092",
            gstin="07AABCS1234H1Z5",
            paytm_mid="SunitaStagingMid001",
            category="kirana", language="en-IN",
            demo_mode=True, lat=28.6139, lng=77.2090,
            customer_tilt={"student": 0.30, "worker": 0.40, "driver": 0.10, "family": 0.15, "senior": 0.05},
            category_tilt={
                "packaged_food": 1.8, "confectionery": 1.6, "beverages": 1.4,
                "drinks": 1.4, "bakery": 1.2, "fresh": 0.8, "staples": 0.7,
            },
        ),
        ShopProfile(
            id="raju-002",
            name="Raju General Store",
            phone="919810000002",
            city="Noida", state="Uttar Pradesh", pincode="201301",
            gstin="09ABCPR5678K1ZM",
            paytm_mid="RajuStagingMid002",
            category="general_store", language="hi-IN",
            demo_mode=True, lat=28.5355, lng=77.3910,
            customer_tilt={"worker": 0.45, "driver": 0.20, "family": 0.20, "student": 0.05, "senior": 0.10},
            category_tilt={
                "staples": 2.0, "edible_oil": 1.8, "branded_staples": 1.6,
                "packaged_food": 1.3, "fresh": 1.0, "cleaning": 0.8, "personal_care": 0.8,
            },
        ),
        ShopProfile(
            id="laxmi-003",
            name="Laxmi Kirana & General",
            phone="919810000003",
            city="Gurgaon", state="Haryana", pincode="122001",
            gstin="06AXMPL9012L1ZQ",
            paytm_mid=None,
            category="kirana", language="en-IN",
            demo_mode=False, lat=28.4595, lng=77.0266,
            customer_tilt={"family": 0.35, "worker": 0.30, "student": 0.15, "driver": 0.10, "senior": 0.10},
            category_tilt={
                "fresh": 2.0, "dairy": 1.8, "bakery": 1.6, "produce": 1.6,
                "packaged_food": 1.2, "staples": 1.0, "cleaning": 0.7,
            },
        ),
        ShopProfile(
            id="vikas-004",
            name="Vikas Departmental",
            phone="919810000004",
            city="Delhi", state="Delhi", pincode="110016",
            gstin="07BVFPK3456N1ZZ",
            paytm_mid=None,
            category="general_store", language="hi-IN",
            demo_mode=False, lat=28.7041, lng=77.1025,
            customer_tilt={"driver": 0.30, "family": 0.30, "worker": 0.25, "senior": 0.10, "student": 0.05},
            category_tilt={
                "personal_care": 1.8, "cleaning": 1.6, "personal_hygiene": 1.6,
                "baby_care": 1.4, "pet_care": 1.2, "stationery": 1.2,
                "packaged_food": 0.8, "confectionery": 0.8,
            },
        ),
    ]


# Segment defaults
_SEGMENT_BASE: Final = {
    "student":   {"avg_ticket": 45.0,  "visit_prob": 0.55, "loyalty": 5},
    "worker":    {"avg_ticket": 95.0,  "visit_prob": 0.75, "loyalty": 8},
    "driver":    {"avg_ticket": 70.0,  "visit_prob": 0.40, "loyalty": 5},
    "family":    {"avg_ticket": 160.0, "visit_prob": 0.45, "loyalty": 7},
    "senior":    {"avg_ticket": 60.0,  "visit_prob": 0.60, "loyalty": 9},
}

# Per-day-of-week bias per segment (Mon=0..Sun=6)
_DOW_BIAS: Final = {
    "student":   {0: 0.8, 1: 0.8, 2: 0.9, 3: 1.0, 4: 1.0, 5: 1.3, 6: 1.2},
    "worker":    {0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.1, 5: 0.9, 6: 0.7},
    "driver":    {0: 1.1, 1: 1.1, 2: 1.1, 3: 1.0, 4: 0.9, 5: 0.9, 6: 0.8},
    "family":    {0: 0.6, 1: 0.6, 2: 0.7, 3: 0.8, 4: 0.9, 5: 1.4, 6: 1.6},
    "senior":    {0: 0.9, 1: 0.9, 2: 0.9, 3: 0.9, 4: 0.8, 5: 0.9, 6: 0.7},
}

# Seasonal tilt: month -> {category: mult} boosts
_SEASONAL_TILT: Final = {
    10: {"festival": 1.5},   # Diwali build
    11: {"festival": 1.8, "packaged_food": 1.2},
    3:  {"festival": 1.3},   # Holi
    4:  {"drinks": 1.4},
    5:  {"drinks": 1.7, "confectionery": 1.4},
    6:  {"drinks": 1.5},
}


def customers_for_shop(shop_id: str, rng: random.Random, count: int) -> list[CustomerPersona]:
    """Generate `count` customers whose dominant shop is `shop_id`."""
    personas: list[CustomerPersona] = []
    names = [
        ("Aarav", "M"), ("Vihaan", "M"), ("Saanvi", "F"), ("Aanya", "F"),
        ("Aditya", "M"), ("Diya", "F"), ("Rohan", "M"), ("Kavya", "F"),
        ("Ishaan", "M"), ("Meera", "F"), ("Arjun", "M"), ("Ananya", "F"),
        ("Kabir", "M"), ("Sneha", "F"), ("Ritika", "F"), ("Siddharth", "M"),
    ]
    segments = list(_SEGMENT_BASE.keys())

    for i in range(count):
        seg = rng.choice(segments)
        base = _SEGMENT_BASE[seg]
        fname = f"{rng.choice(names)[0]} {rng.choice(['Sharma', 'Verma', 'Gupta', 'Jain', 'Singh', 'Agarwal', 'Iyer', 'Das', 'Khan', 'Patel'])}"
        seg_factor = {"student": 0.7, "worker": 1.0, "driver": 0.85, "family": 1.3, "senior": 0.9}[seg]
        avg_ticket = round(base["avg_ticket"] * seg_factor * rng.uniform(0.6, 1.4), 2)
        personas.append(CustomerPersona(
            id=f"cust-{rng.randint(100000, 999999)}",
            name=fname,
            phone=f"91{str(rng.randint(7000000000, 9999999999))}",
            segment=seg,
            age=rng.randint(18, 65),
            avg_ticket=avg_ticket,
            visit_prob=round(base["visit_prob"] * rng.uniform(0.6, 1.4), 3),
            dow_bias=_DOW_BIAS[seg],
            seasonal_tilt=_SEASONAL_TILT,
            preferred_shop=shop_id,
            loyalty=max(1, min(10, round(base["loyalty"] * rng.uniform(0.7, 1.3)))),
        ))
    return personas


__all__ = ["ShopProfile", "CustomerPersona", "demo_shops", "customers_for_shop"]