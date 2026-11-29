"""Data generators for every table, in dependency order.

All generation is local (no Paytm calls).  Paytm-owned records live in
backup_paytm.py; here we stitch them together via plain-ID references.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import random
from datetime import date, datetime, time, timedelta

from .catalog import WEEKDAY_FACTOR, catalog, seasonal_factor
from .config import SEED_DAYS, SEED_RNG_SEED
from .entities import demo_shops, customers_for_shop


def money(x: float | int) -> Decimal:
    return Decimal(str(round(float(x), 2))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def gen_shops(rng: random.Random) -> list[dict]:
    out = []
    for s in demo_shops(rng):
        out.append({
            "id": s.id,
            "name": s.name,
            "phone": s.phone,
            "city": s.city,
            "state": s.state,
            "pincode": s.pincode,
            "gstin": s.gstin,
            "paytm_mid": s.paytm_mid,
            "category": s.category,
            "language": s.language,
            "demo_mode": s.demo_mode,
            "lat": s.lat,
            "lng": s.lng,
            "customer_tilt": s.customer_tilt,
            "category_tilt": s.category_tilt,
            "created_at": (datetime.today() - timedelta(days=SEED_DAYS)).isoformat(),
        })
    return out


def gen_customers(rng: random.Random, shops: list[dict]) -> list[dict]:
    out = []
    for s in shops:
        for c in customers_for_shop(s["id"], rng, 100):
            out.append({
                "id": c.id,
                "name": c.name,
                "phone": c.phone,
                "segment": c.segment,
                "age": c.age,
                "segment_avg_ticket": float(c.avg_ticket),
                "visit_prob": c.visit_prob,
                "dow_bias": c.dow_bias,
                "seasonal_tilt": c.seasonal_tilt,
                "preferred_shop": c.preferred_shop,
                "loyalty": c.loyalty,
                "created_at": datetime.today().isoformat(),
            })
    return out


def gen_stock_items(rng: random.Random) -> list[dict]:
    out = []
    for p in catalog():
        out.append({
            "id": p["id"],
            "name": p["name"],
            "name_hi": p["name_hi"],
            "aliases": p["aliases"],
            "category": p["category"],
            "hsn": p["hsn"],
            "gst_rate": p["gst_rate"],
            "mrp": float(money(p["mrp"])),
            "cost": float(money(p["cost"])),
            "unit": p["unit"],
            "threshold": p["threshold"],
            "supplier": p["supplier"],
            "tags": p["tags"],
            "popularity": p["pop"],
            "mode": p["mode"],
            "base": p["base"],
            "loose_unit_price": p["loose"],
            "pack_size": p["pack_size"],
            "parent_pack_id": p["parent"],
            "shelf_life_days": p["expiry_days"],
            "stock": p["stock"],
            "created_at": datetime.today().isoformat(),
        })
    return out


def gen_stock_movements(rng: random.Random, shops: list[dict],
                        stock_items: list[dict], start: date) -> list[dict]:
    """Initial GRNs at day 0 so shelves are full. One movement per item per shop demo-mode only."""
    out = []
    suppliers = {1: "Agra Wholesale Distributors", 2: "Delhi dairy cooperative",
                 3: "Punjab mandi", 4: "Diwali wholesale market",
                 5: "Gurgaon Electronics & Mobile Mart"}
    for s in shops:
        if not s["demo_mode"]:
            continue
        for item in stock_items:
            qty = max(item["threshold"], rng.randint(item["threshold"], item["threshold"] + 40))
            cost = money(item["cost"])
            total = money(qty * float(cost))
            out.append({
                "id": f"grn-{s['id']}-{item['id']}",
                "shop_id": s["id"],
                "item_id": item["id"],
                "movement_type": "in",
                "qty": qty,
                "unit": item["unit"],
                "purchase_price": float(cost),
                "total_amount": float(total),
                "supplier_name": suppliers.get(item["supplier"], "Local supplier"),
                "batch_no": f"BATCH-{item['id']}-{start.strftime('%Y%m%d')}",
                "expiry_at": (start + timedelta(days=item["shelf_life_days"] or 180)).isoformat() if item["shelf_life_days"] else None,
                "created_at": datetime.combine(start, time(9, 0)).isoformat(),
            })
    return out


def gen_prices(rng: random.Random, stock_items: list[dict],
               shops: list[dict], start: date) -> list[dict]:
    """Snapshot current MRP rows as 'products_prices' + 'mrp_history' per shop/item."""
    prices, history = [], []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for item in stock_items:
            mrp = money(item["mrp"] * rng.uniform(0.98, 1.02))
            prices.append({
                "id": f"price-{s['id']}-{item['id']}-{daykey(start)}",
                "shop_id": s["id"],
                "item_id": item["id"],
                "mrp": float(mrp),
                "selling_price": float(mrp),
                "effective_from": start.isoformat(),
                "effective_to": None,
            })
            history.append({
                "id": f"mrh-{s['id']}-{item['id']}-{daykey(start)}",
                "shop_id": s["id"],
                "item_id": item["id"],
                "old_mrp": None,
                "new_mrp": float(mrp),
                "reason": "initial listing",
                "changed_at": datetime.combine(start, time(9, 30)).isoformat(),
            })
    return prices, history


def _day_items(rng, stock_items, shop_tilt, month, weekday):
    """Pick items sold today, weighted by popularity * seasonal * weekday factor."""
    weighted = []
    for it in stock_items:
        sf = seasonal_factor(month, it["category"])
        w = it["popularity"] * sf * WEEKDAY_FACTOR[weekday] * shop_tilt.get(it["category"], 1.0)
        if w > 0:
            weighted.append((it, w))
    total = sum(w for _, w in weighted)
    if total == 0:
        weighted = [(it, 1.0) for it in stock_items]
        total = len(weighted)
    pick_n = rng.randint(3, 9)
    picks = rng.choices(weighted, weights=[w / total for _, w in weighted], k=pick_n)
    counts = {}
    for it, _ in picks:
        counts[it["id"]] = counts.get(it["id"], 0) + rng.randint(1, 3)
    return counts


def count_basket(total_target: float, items: dict, prices: dict, rng):
    """Greedy-ish: shrink counts until basket <= target (keeps linked math exact)."""
    chosen = {k: v for k, v in items.items() if v > 0}
    basket_total = sum(prices[i]["mrp"] * q for i, q in chosen.items())
    while basket_total > total_target and chosen:
        pid = max(chosen, key=lambda p: prices[p]["mrp"])
        chosen[pid] -= 1
        if chosen[pid] == 0:
            del chosen[pid]
        basket_total = sum(prices[i]["mrp"] * q for i, q in chosen.items())
    return chosen


def gen_orders(rng: random.Random, shops: list[dict], customers: list[dict],
               stock_items: list[dict], start: date, days: int,
               txn_cap: int) -> dict:
    """Generate invoices + invoice_items + khata ledgers for every day."""
    by_id = {s["id"]: s for s in shops}
    items_by_id = {p["id"]: p for p in stock_items}
    cust_by_shop: dict[str, list[dict]] = {}
    for c in customers:
        cust_by_shop.setdefault(c["preferred_shop"], []).append(c)

    invoices, items, khata_e, khata_p = [], [], [], []
    counter = 1
    generated = 0

    pay_mode_pool = ["upi", "cash", "card"]
    pay_weights = [0.55, 0.35, 0.10]

    for day_offset in range(days):
        d = start + timedelta(days=day_offset)
        remaining_days = days - day_offset
        remaining_cap = txn_cap - generated
        if remaining_cap <= 0:
            break
        # Spread bills evenly across days and shops
        target_today = max(1, round(remaining_cap / remaining_days / len(shops)))

        for s in shops:
            if generated >= txn_cap:
                break
            if s["demo_mode"] and rng.random() > 0.9:
                continue  # occasional closed day
            shop_custs = cust_by_shop.get(s["id"], [])
            today_count = 0
            for c in shop_custs:
                if generated >= txn_cap or today_count >= target_today:
                    break
                if rng.random() > c["visit_prob"] * WEEKDAY_FACTOR[d.weekday()]:
                    continue
                month, wd = d.month, d.weekday()
                counts = _day_items(rng, stock_items, s.get("category_tilt", {}), month, wd)
                if not counts:
                    continue
                prices = {p["id"]: p for p in stock_items}
                target = round(c["segment_avg_ticket"] * rng.uniform(0.5, 1.6), 2)
                basket = count_basket(target, counts, prices, rng)
                if not basket:
                    continue

                subtotal = sum(prices[p]["mrp"] * q for p, q in basket.items())
                if subtotal == 0:
                    continue
                cgst = round(subtotal * 0.5 * 0.05, 2)    # flat 5% assumption for simplicity
                sgst = cgst
                grand = round(subtotal + cgst + sgst, 2)
                inv_date = datetime.combine(d, time(rng.randint(9, 21), rng.randint(0, 59)))
                paymode = rng.choices(pay_mode_pool, weights=pay_weights, k=1)[0]
                source_pool = ["pos", "pos", "pos", "phone_order", "online"]
                order_source = rng.choice(source_pool)

                inv_id = f"ORD-{inv_date.strftime('%Y%m%d')}-{counter:04d}"
                inv = {
                    "id": inv_id,
                    "shop_id": s["id"],
                    "customer_id": c["id"],
                    "order_date": inv_date.isoformat(),
                    "payment_mode": paymode,
                    "subtotal": float(subtotal),
                    "cgst": float(cgst),
                    "sgst": float(sgst),
                    "grand_total": float(grand),
                    "discount": 0.0,
                    "order_source": order_source,
                    "bill_photo_url": None,
                    "paytm_link_id": None,
                    "paytm_order_id": None,        # logged pay-to-merchant link/reference
                    "paytm_txn_id": None,          # paytm-side txn id (logical ref only)
                    "paytm_link_url": None,
                }
                invoices.append(inv)
                generated += 1
                counter += 1
                today_count += 1

                for pid, qty in basket.items():
                    p = prices[pid]
                    line = round(p["mrp"] * qty, 2)
                    items.append({
                        "id": f"II-{inv_id}-{pid}",
                        "invoice_id": inv_id,
                        "item_id": pid,
                        "qty": qty,
                        "unit": p["unit"],
                        "rate": float(p["mrp"]),
                        "gst_rate": p["gst_rate"],
                        "line_total": float(line),
                    })

                # Khata: credit-sale (udhaar) with repayment variety
                if paymode == "upi" and rng.random() < 0.30:
                    due = d + timedelta(days=rng.randint(2, 14))
                    uid = f"KHE-{inv_id}"
                    khata_type = rng.choice(["credit_sale", "credit_sale", "manual_advance"])
                    if khata_type == "manual_advance":
                        # customer paid ahead for future udhaar
                        khata_e.append({
                            "id": uid,
                            "shop_id": s["id"],
                            "customer_id": c["id"],
                            "invoice_id": inv_id,
                            "type": "manual_advance",
                            "amount": float(grand),
                            "balance": float(grand),
                            "created_at": inv_date.isoformat(),
                        })
                        # advance fully settled at same time
                        khata_p.append({
                            "id": f"KHP-{uid}-1",
                            "khata_entry_id": uid,
                            "shop_id": s["id"],
                            "customer_id": c["id"],
                            "amount": float(grand),
                            "mode": "cash",
                            "paid_at": inv_date.isoformat(),
                            "note": "Advance paid at counter",
                        })
                    else:
                        khata_e.append({
                            "id": uid,
                            "shop_id": s["id"],
                            "customer_id": c["id"],
                            "invoice_id": inv_id,
                            "type": khata_type,
                            "amount": float(grand),
                            "balance": float(grand),
                            "created_at": inv_date.isoformat(),
                        })
                        # repayment: 55% full, 30% partial split, 15% writeoff
                        roll = rng.random()
                        if roll < 0.55:
                            khata_p.append({
                                "id": f"KHP-{uid}-1",
                                "khata_entry_id": uid,
                                "shop_id": s["id"],
                                "customer_id": c["id"],
                                "amount": float(grand),
                                "mode": "upi",
                                "paid_at": (inv_date + timedelta(days=3)).isoformat(),
                                "note": "UPI repayment",
                            })
                        elif roll < 0.85:
                            # partial split over two dates
                            half = round(float(grand) / 2, 2)
                            khata_p.append({
                                "id": f"KHP-{uid}-1",
                                "khata_entry_id": uid,
                                "shop_id": s["id"],
                                "customer_id": c["id"],
                                "amount": half,
                                "mode": rng.choice(["cash", "upi"]),
                                "paid_at": (inv_date + timedelta(days=3)).isoformat(),
                                "note": "Partial repayment 1/2",
                            })
                            khata_p.append({
                                "id": f"KHP-{uid}-2",
                                "khata_entry_id": uid,
                                "shop_id": s["id"],
                                "customer_id": c["id"],
                                "amount": round(float(grand) - half, 2),
                                "mode": rng.choice(["cash", "upi"]),
                                "paid_at": (inv_date + timedelta(days=7)).isoformat(),
                                "note": "Partial repayment 2/2",
                            })
                        else:
                            # writeoff: small balance written off by shopkeeper
                            writeoff_amt = min(float(grand), round(rng.uniform(10, 200), 2))
                            khata_p.append({
                                "id": f"KHP-{uid}-1",
                                "khata_entry_id": uid,
                                "shop_id": s["id"],
                                "customer_id": c["id"],
                                "amount": writeoff_amt,
                                "mode": "writeoff",
                                "paid_at": (inv_date + timedelta(days=rng.randint(5, 30))).isoformat(),
                                "note": "Written off by shopkeeper",
                            })

    return {
        "invoices": invoices,
        "invoice_items": items,
        "khata_entries": khata_e,
        "khata_payments": khata_p,
        "generated": generated,
    }


def gen_reorder_drafts(rng: random.Random, shops: list[dict],
                       stock_items: list[dict], as_of: date) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for it in stock_items:
            if rng.random() < 0.18:
                qty = max(it["threshold"], rng.randint(it["threshold"], it["threshold"] + 10))
                out.append({
                    "id": f"RO-{s['id']}-{it['id']}",
                    "shop_id": s["id"],
                    "item_id": it["id"],
                    "suggested_qty": qty,
                    "supplier": it["supplier"],
                    "status": rng.choice(["pending", "approved", "ordered"]),
                    "notes": f"Auto-drafted {as_of.isoformat()}",
                    "created_at": datetime.combine(as_of, time(18, 0)).isoformat(),
                })
    return out


def gen_pnl(rng: random.Random, shops: list[dict], start: date, days: int) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for i in range(days):
            d = start + timedelta(days=i)
            rev = round(rng.uniform(3000, 12000), 2)
            out.append({
                "id": f"PNL-{s['id']}-{d.isoformat()}",
                "shop_id": s["id"],
                "for_date": d.isoformat(),
                "revenue": rev,
                "expenses": round(rev * rng.uniform(0.55, 0.80), 2),
                "created_at": datetime.combine(d, time(23, 0)).isoformat(),
            })
    return out


def gen_cash_flow(rng, shops, start: date, days: int) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        for i in range(days):
            d = start + timedelta(days=i)
            out.append({
                "id": f"CF-{s['id']}-{d.isoformat()}",
                "shop_id": s["id"],
                "for_date": d.isoformat(),
                "inflow": round(rng.uniform(2500, 11000), 2),
                "outflow": round(rng.uniform(1500, 9000), 2),
                "created_at": datetime.combine(d, time(23, 30)).isoformat(),
            })
    return out


def gen_credit_health(rng: random.Random, shops: list[dict]) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        out.append({
            "id": f"CH-{s['id']}",
            "shop_id": s["id"],
            "score": rng.randint(620, 820),
            "udhaar_outstanding": round(rng.uniform(0, 25000), 2),
            "repay_rate": round(rng.uniform(0.75, 1.0), 2),
            "created_at": datetime.today().isoformat(),
        })
    return out


def gen_loan_offers(rng: random.Random, shops: list[dict]) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        if rng.random() < 0.5:
            out.append({
                "id": f"LO-{s['id']}",
                "shop_id": s["id"],
                "amount": rng.choice([50000, 100000, 200000]),
                "rate": rng.choice([12, 14, 16]),
                "tenure_months": rng.choice([6, 12, 18]),
                "status": rng.choice(["offered", "accepted"]),
                "created_at": datetime.today().isoformat(),
            })
    return out


def gen_device_health(rng: random.Random, shops: list[dict]) -> list[dict]:
    out = []
    for s in shops:
        if not s["demo_mode"]:
            continue
        out.append({
            "id": f"DH-{s['id']}",
            "shop_id": s["id"],
            "device_id": f"POS-{rng.randint(1000, 9999)}",
            "battery": rng.randint(60, 100),
            "last_sync": datetime.today().isoformat(),
            "status": rng.choice(["online", "online", "online", "degraded"]),
            "created_at": datetime.today().isoformat(),
        })
    return out


def daykey(d: date) -> str:
    return d.strftime("%Y%m%d")


__all__ = [
    "money", "gen_shops", "gen_customers", "gen_stock_items", "gen_stock_movements",
    "gen_prices", "gen_orders", "gen_reorder_drafts", "gen_pnl", "gen_cash_flow",
    "gen_credit_health", "gen_loan_offers", "gen_device_health", "count_basket",
    "daykey",
]