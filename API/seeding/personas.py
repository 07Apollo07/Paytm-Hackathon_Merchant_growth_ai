"""The merchant pool: Sunita, Raju, Gupta and Shinde (the demo story), then generated Pune shops.

The full pool is 50 (entry-level 15, small 15, mid & large 8, online 7, omni-channel 5, as in
the console mock). The seeder takes the first SEED_MERCHANTS (default 10); after the fixed four
the generated shops rotate through the segments, so any first N covers every segment.
All names, phones, MIDs and VPAs are synthetic.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

AREAS: dict[str, tuple[float, float, str]] = {
    "Kothrud": (18.5074, 73.8077, "411038"),
    "Hadapsar": (18.5089, 73.9260, "411028"),
    "Baner": (18.5590, 73.7868, "411045"),
    "Aundh": (18.5580, 73.8075, "411007"),
    "Wakad": (18.5990, 73.7600, "411057"),
    "Karve Nagar": (18.4900, 73.8200, "411052"),
    "Shivajinagar": (18.5308, 73.8475, "411005"),
    "Viman Nagar": (18.5679, 73.9143, "411014"),
    "Kharadi": (18.5515, 73.9348, "411014"),
    "Warje": (18.4860, 73.7980, "411058"),
    "Kondhwa": (18.4670, 73.8900, "411048"),
    "Deccan": (18.5167, 73.8400, "411004"),
}

SEGMENT_DEVICE = {"entry_level": "qr", "small": "soundbox", "mid_large": "edc", "online": "gateway", "omni": "multi"}
# typical daily Paytm volume (₹) and ticket size (₹) per segment, for console merchants
SEGMENT_VOLUME = {
    "entry_level": (1_600, 70), "small": (5_500, 140), "mid_large": (16_000, 420),
    "online": (24_000, 650), "omni": (38_000, 520),
}


@dataclass
class Persona:
    key: str
    person: str
    shop: str
    segment: str
    category: str
    area: str
    language: str
    paytm_months: int
    detailed: bool = False             # full stock/bills/khata simulation
    trend: float = 0.0                 # daily volume drift over history (-0.5 .. +0.5)
    going_quiet: bool = False          # volume collapses in the last ~3 weeks
    device_silent_hours: int | None = None
    gstin: str | None = None
    extra: dict = field(default_factory=dict)


SUNITA = Persona(
    key="sunita", person="Sunita Patil", shop="Patil Kirana Stores", segment="small",
    category="kirana", area="Kothrud", language="mr", paytm_months=14, detailed=True,
    trend=0.12, gstin="27AAAPP0000A1Z5",
)
RAJU = Persona(
    key="raju", person="Raju Sabziwala", shop="Raju Sabzi Bhandar", segment="entry_level",
    category="vegetables", area="Hadapsar", language="hi", paytm_months=3, detailed=True,
    trend=0.25,
)
# Named in the console mock's "Needs a person" list
GUPTA = Persona(
    key="gupta", person="Ramesh Gupta", shop="Gupta General Store", segment="small",
    category="general_store", area="Kothrud", language="hi", paytm_months=22,
    device_silent_hours=52,
)
SHINDE = Persona(
    key="shinde", person="Prakash Shinde", shop="Shinde Medicals", segment="mid_large",
    category="medical", area="Baner", language="mr", paytm_months=30,
    extra={"support_question": "Why do two offers have different APRs?"},
)

_SURNAMES = ["Joshi", "Kulkarni", "Pawar", "Deshmukh", "Jadhav", "More", "Kale", "Gaikwad",
             "Bhosale", "Chavan", "Shaikh", "Agarwal", "Jain", "Mehta", "Nair", "Reddy",
             "Iyer", "Khan", "Sayyed", "Patel", "Wagh", "Sawant", "Thorat", "Mane"]
_FIRST = ["Anil", "Sunil", "Vijay", "Asha", "Manisha", "Rahul", "Imran", "Neha", "Sanjay",
          "Kavita", "Ganesh", "Pooja", "Ajay", "Farhan", "Swati", "Deepak", "Rekha", "Nitin"]
_SHOP_TYPES = {
    "entry_level": [("Vegetables", "vegetables"), ("Tea Stall", "tea_stall"), ("Fruit Cart", "fruits"),
                    ("Pan Shop", "pan_shop"), ("Flowers", "flowers")],
    "small": [("Kirana", "kirana"), ("Provision Stores", "kirana"), ("General Store", "general_store"),
              ("Dairy", "dairy"), ("Bakery", "bakery")],
    "mid_large": [("Medicals", "medical"), ("Supermarket", "supermarket"), ("Hardware", "hardware"),
                  ("Electronics", "electronics")],
    "online": [("Foods (online)", "cloud_kitchen"), ("Fashion (online)", "apparel"),
               ("Organics (online)", "grocery_online")],
    "omni": [("Mart", "supermarket"), ("Sweets & Farsan", "sweets"), ("Mobile World", "electronics")],
}
_LANG_BY_SURNAME = {"Shaikh": "hi", "Agarwal": "hi", "Jain": "hi", "Mehta": "hi", "Khan": "hi",
                    "Sayyed": "hi", "Patel": "hi", "Nair": "en", "Reddy": "en", "Iyer": "en"}


def all_personas(rng: random.Random) -> list[Persona]:
    fixed = [SUNITA, RAJU, GUPTA, SHINDE]
    targets = {"entry_level": 15, "small": 15, "mid_large": 8, "online": 7, "omni": 5}
    for p in fixed:
        targets[p.segment] -= 1

    out = list(fixed)
    used: set[str] = {p.shop for p in fixed}
    areas = list(AREAS)
    n = 0
    for segment, count in targets.items():
        for _ in range(count):
            while True:
                surname = rng.choice(_SURNAMES)
                label, category = rng.choice(_SHOP_TYPES[segment])
                shop = f"{surname} {label}"
                if shop not in used:
                    used.add(shop)
                    break
            n += 1
            roll = rng.random()
            out.append(Persona(
                key=f"m{n:02d}",
                person=f"{rng.choice(_FIRST)} {surname}",
                shop=shop,
                segment=segment,
                category=category,
                area=rng.choice(areas),
                language=_LANG_BY_SURNAME.get(surname, "mr"),
                paytm_months=rng.randint(4, 40),
                trend=round(rng.uniform(-0.25, 0.35), 2),
                going_quiet=roll < 0.12,
                device_silent_hours=(rng.choice([20, 30, 75, 120])
                                     if segment in ("small", "mid_large") and roll > 0.9 else None),
                gstin=None,
            ))
    # After the fixed four, interleave segments so any first N merchants cover every segment.
    rotation = ["online", "omni", "entry_level", "small", "mid_large"]
    by_seg = {s: [p for p in out[len(fixed):] if p.segment == s] for s in rotation}
    mixed: list[Persona] = []
    while any(by_seg.values()):
        for s in rotation:
            if by_seg[s]:
                mixed.append(by_seg[s].pop(0))
    return list(fixed) + mixed


# Customer name pool for Sunita (Kothrud) and Raju (Hadapsar)
CUSTOMER_FIRST = ["Aarti", "Abhijit", "Aditi", "Ajinkya", "Akshay", "Amol", "Anand", "Anjali",
                  "Ashwini", "Bhagyashree", "Chetan", "Darshana", "Dattatray", "Dhanashree",
                  "Ganesh", "Gauri", "Hemant", "Jayashree", "Kalpana", "Ketan", "Komal", "Mahesh",
                  "Manoj", "Mrunal", "Nilesh", "Pallavi", "Prasad", "Pratiksha", "Rajesh",
                  "Rohini", "Sachin", "Sagar", "Sandeep", "Shital", "Shubham", "Snehal", "Sonali",
                  "Suresh", "Swapnil", "Tejas", "Ujwala", "Vaibhav", "Varsha", "Vinod", "Yogesh",
                  "Ayesha", "Salim", "Zoya", "Javed", "Farida", "Priya", "Ramesh", "Sunita", "Kiran"]
CUSTOMER_LAST = ["Kulkarni", "Joshi", "Deshpande", "Patil", "Pawar", "Jadhav", "Shinde", "More",
                 "Gokhale", "Apte", "Bhide", "Gadgil", "Shaikh", "Pathan", "Sayyed", "Chavan",
                 "Kamble", "Salunkhe", "Phadke", "Ranade"]
