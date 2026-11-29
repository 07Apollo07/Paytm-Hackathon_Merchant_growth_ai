"""Generate every seed row for API/db/schema.sql.

Every merchant is simulated day by day for HISTORY_DAYS (default 2 years) up to the demo
date, from the catalog for its shop type. So the numbers agree with each other:
  * stock_items.qty_on_hand == SUM(stock_movements.qty)
  * every Paytm-paid bill has a matching SUCCESS order + transaction for the same amount
  * settlements (T+1) == that day's SUCCESS Paytm transactions minus refunds
  * khata payments close their entries; only the demo's pinned entries stay owed
Before a merchant joined Paytm (`paytm_since`) its sales are cash, card or other UPI apps.

Rows are written to a sink one merchant at a time (two years x 50 shops doesn't fit in memory).
Only raw facts are generated. Computed tables (daily_hisaab, pnl_snapshots, cash_flow_forecasts,
credit_health, loan_offers, reorder_drafts) are left empty: the API's engines own them.

Demo pins (Sunita only): 3 owed khata entries, 6 sweets boxes, the Shree Traders bill awaiting
review, the ₹340 fake-payment claim. Raju: 3 months on Paytm and a WhatsApp loan question.
"""

from __future__ import annotations

import bisect
import hashlib
import itertools
import json
import math
import random
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Protocol

from . import config
from .catalog import (CATEGORY_TEMPLATE, DISTRIBUTOR_NAMES, DISTRIBUTOR_TYPES, OIL_PENDING_RATE, OIL_RATE_STEPS,
                      PERISHABLE_MAX_SHELF, TEMPLATES, Item, festival_closeness, month_factor)
from .personas import (AREAS, CUSTOMER_FIRST, CUSTOMER_LAST, GUPTA, RAJU, SEGMENT_DEVICE, SHINDE, SUNITA, Persona,
                       all_personas)

IST = timezone(timedelta(hours=5, minutes=30))
WEEKDAY = (0.92, 0.88, 0.90, 0.94, 1.02, 1.18, 1.16)  # Mon..Sun footfall

# Insert order respects foreign keys.
TABLE_ORDER = [
    "merchants", "shops", "customers", "consent_records", "events", "distributors",
    "stock_items", "purchase_bills", "purchase_bill_items", "bills", "bill_items",
    "khata_entries", "khata_payments", "stock_movements", "expenses", "fake_payment_alerts",
    "lenders", "device_health",
    "backup_paytm_orders", "backup_paytm_transactions", "backup_paytm_refunds",
    "backup_paytm_settlements", "backup_paytm_payment_links", "backup_paytm_link_transactions",
    "backup_paytm_subscriptions", "backup_paytm_qr_codes",
]

# Per segment: bills a day, named customers, share of named-customer bills on khata, monthly
# costs (₹), Paytm share (when joining → today), other UPI apps, card (non-Paytm acquirer), and
# `more`: chance each bill has one more item (bigger stores, bigger baskets).
SEGMENTS = {
    "entry_level": dict(bills=45, customers=40, khata=0.02, rent=3000, elec=600, salary=0,
                        paytm=(0.48, 0.62), other_upi=0.06, card=0.0, more=0.40),
    "small": dict(bills=60, customers=160, khata=0.035, rent=15000, elec=2600, salary=8000,
                  paytm=(0.66, 0.74), other_upi=0.04, card=0.0, more=0.50),
    "mid_large": dict(bills=40, customers=220, khata=0.01, rent=35000, elec=6000, salary=24000,
                      paytm=(0.50, 0.60), other_upi=0.05, card=0.20, more=0.68),
    "online": dict(bills=35, customers=300, khata=0.0, rent=20000, elec=3000, salary=30000,
                   paytm=(0.92, 0.95), other_upi=0.0, card=0.05, more=0.60),
    "omni": dict(bills=75, customers=300, khata=0.0, rent=60000, elec=9000, salary=60000,
                 paytm=(0.65, 0.75), other_upi=0.04, card=0.15, more=0.68),
}
DEVICE_FOR = {"soundbox": "soundbox", "edc": "edc", "multi": "edc", "qr": "qr"}


class Sink(Protocol):
    def write(self, table: str, rows: list[dict]) -> None: ...


class CountSink:
    def __init__(self):
        self.counts: dict[str, int] = defaultdict(int)

    def write(self, table: str, rows: list[dict]) -> None:
        self.counts[table] += len(rows)


def at(d: date, h: int = 0, m: int = 0, s: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=IST)


def ts(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def paise(rupees: float) -> int:
    return int(round(rupees * 100))


def hsh(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:32]


def minus_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 - n, 12)
    return date(d.year + y, m + 1, min(d.day, 28))


class Gen:
    def __init__(self, sink: Sink, seed: int = config.RNG_SEED):
        self.sink = sink
        self.rng = random.Random(seed)
        self._idrng = random.Random(seed ^ 0x5EED)
        self.t: dict[str, list[dict]] = defaultdict(list)
        self.D = config.DEMO_DATE
        self.NOW = datetime.combine(self.D, config.DEMO_TIME, tzinfo=IST)
        self.report: dict[str, object] = {}
        self._link_ids: set[str] = set()

    # ---------------------------------------------------------------- helpers
    def uid(self) -> str:
        return str(uuid.UUID(int=self._idrng.getrandbits(128), version=4))

    def add(self, table: str, **row) -> dict:
        row = {"id": self.uid(), **row}
        self.t[table].append(row)
        return row

    def flush(self):
        for table in TABLE_ORDER:
            rows = self.t.pop(table, None)
            if rows:
                self.sink.write(table, rows)
        self.t.clear()

    # ---------------------------------------------------------------- Paytm mock (per merchant)
    def _paytm_reset(self, mid: str, code: str, idx: int):
        self.mid, self.code, self.idx = mid, code, idx
        self.order_seq = itertools.count(1)
        self.txn_seq = itertools.count(1)
        self.daily_paytm: dict[date, list[int]] = defaultdict(lambda: [0, 0])
        self.daily_refunds: dict[date, int] = defaultdict(int)

    def paytm_pay(self, dt: datetime, amount_paise: int, payer_hash: str | None, status: str = "SUCCESS",
                  mode: str = "UPI") -> tuple[str, str]:
        """Record one Paytm order + transaction (what Paytm would hold). Returns (order_id, txn_id)."""
        order_id = f"ORD{dt:%Y%m%d}{self.code}{next(self.order_seq):06d}"
        txn_id = f"{dt:%Y%m%d}{self.idx:03d}{next(self.txn_seq):09d}"
        done = dt + timedelta(seconds=self.rng.randint(2, 9))
        self.add("backup_paytm_orders", paytm_order_id=order_id, paytm_mid=self.mid, paytm_txn_id=txn_id, cust_id=None,
                 amount_paise=amount_paise, currency="INR", payment_mode=mode,
                 status="SUCCESS" if status == "SUCCESS" else "FAILED", txn_token=None,
                 created_at=ts(dt), updated_at=ts(done), source="local_mock")
        resp = ('{"STATUS": "TXN_SUCCESS", "RESPCODE": "01", "RESPMSG": "Txn Success"}' if status == "SUCCESS"
                else '{"STATUS": "TXN_FAILURE", "RESPCODE": "227", "RESPMSG": "Payment declined by bank"}')
        self.add("backup_paytm_transactions", paytm_txn_id=txn_id, paytm_order_id=order_id, paytm_mid=self.mid,
                 amount_paise=amount_paise, payment_mode=mode, payer_hash=payer_hash, status=status,
                 txn_token=None, response_json=resp, created_at=ts(dt), updated_at=ts(done), source="local_mock")
        if status == "SUCCESS":
            bucket = self.daily_paytm[dt.date()]
            bucket[0] += amount_paise
            bucket[1] += 1
        return order_id, txn_id

    def paytm_refund(self, order_id: str, txn_id: str, dt: datetime, amount_paise: int):
        self.add("backup_paytm_refunds", paytm_ref_id=f"REF{dt:%Y%m%d%H%M%S}{self.idx:02d}{txn_id[-6:]}",
                 paytm_order_id=order_id, paytm_txn_id=txn_id, amount_paise=amount_paise,
                 preferred_destination="TO_SOURCE", status="SUCCESS", failure_reason=None,
                 created_at=ts(dt), updated_at=ts(dt + timedelta(minutes=3)), source="local_mock")
        self.daily_refunds[dt.date()] += amount_paise

    def paytm_link(self, dt: datetime, amount_paise: int, name: str, phone: str | None) -> dict:
        while True:
            link_id = str(self.rng.randrange(10**11, 10**12))
            if link_id not in self._link_ids:
                self._link_ids.add(link_id)
                break
        return self.add("backup_paytm_payment_links", paytm_link_id=link_id, paytm_mid=self.mid,
                        link_url=f"https://paytm.me/demo/{link_id}", link_type="FIXED", link_name="Khata",
                        link_description="Khata dues", customer_name=name, customer_email=None,
                        customer_phone=phone, amount_paise=amount_paise,
                        expiry_time=ts(dt + timedelta(days=7)), status="ACTIVE",
                        created_at=ts(dt), updated_at=ts(dt), source="local_mock")

    def settlements(self):
        for day, (amt, cnt) in sorted(self.daily_paytm.items()):
            settle = day + timedelta(days=1)
            if settle > self.D:
                continue
            self.add("backup_paytm_settlements", paytm_settlement_id=f"STL{self.mid[-8:]}{day:%Y%m%d}",
                     paytm_mid=self.mid, settled_date=settle.isoformat(), summary_type="transaction_list",
                     total_amount_paise=amt - self.daily_refunds.get(day, 0), txn_count=cnt, file_url=None,
                     created_at=ts(at(settle, 9, 30)), source="local_mock")

    # ---------------------------------------------------------------- merchant, shop, devices, customers
    def merchant_and_shop(self, p: Persona, idx: int) -> tuple[dict, dict, str]:
        since = minus_months(self.D, p.paytm_months)
        opened = self.D - timedelta(days=config.HISTORY_DAYS)
        letters = "".join(ch for ch in p.shop.title() if ch.isalpha())[:8]
        mid = f"{letters}{self.rng.randrange(10**11, 10**12)}"
        m = self.add("merchants", name=p.person, phone=f"98000{idx:05d}", paytm_mid=mid,
                     paytm_since=since.isoformat(), segment=p.segment, language=p.language, demo_mode=1,
                     consent_status="granted", created_at=ts(at(opened, 10)))
        lat, lng, pin = AREAS[p.area]
        s = self.add("shops", merchant_id=m["id"], name=p.shop, category=p.category,
                     device_type=SEGMENT_DEVICE[p.segment], address=f"Shop {idx}, {p.area}, Pune",
                     area=p.area, city="Pune", pincode=pin,
                     lat=round(lat + self.rng.uniform(-0.006, 0.006), 5),
                     lng=round(lng + self.rng.uniform(-0.006, 0.006), 5),
                     gstin=p.gstin, created_at=ts(at(opened, 10)))
        scopes = ["payments", "khata", "credit"] + (["seasonal", "location"] if p is SUNITA else [])
        for scope in scopes:
            self.add("consent_records", merchant_id=m["id"], scope=scope, granted_at=ts(at(since, 10, 5)),
                     revoked_at=None, version="v1")
        self.add("backup_paytm_qr_codes", paytm_qr_id=f"QR{mid[-10:]}", paytm_mid=mid, paytm_order_id=None,
                 amount_paise=None, type="STATIC", status="ACTIVE", qr_data=None, qr_image_url=None,
                 created_at=ts(at(since, 10)), source="local_mock")
        return m, s, mid

    def device(self, shop_id: str, kind: str, silent_hours: int | None = None):
        if silent_hours:
            last_seen = self.NOW - timedelta(hours=silent_hours)
            self.add("device_health", shop_id=shop_id, device_id=f"SBX{self.rng.randrange(10**7, 10**8)}",
                     device_type=kind, battery_level=self.rng.choice([0, 3, 8]), network_status="offline",
                     announcement_status="failing", volume_level=self.rng.choice([0, 40, 70]),
                     monthly_fee_paise=paise(125) if kind == "soundbox" else paise(499),
                     last_seen_at=ts(last_seen),
                     ticket_id=f"TKT{self.rng.randrange(10**6, 10**7)}" if silent_hours > 72 else None,
                     status="silent")
            self.add("events", shop_id=shop_id, source="system", type="device_silent",
                     payload=json.dumps({"device_type": kind, "silent_hours": silent_hours}),
                     occurred_at=ts(last_seen + timedelta(hours=2)), processed_at=None)
            return
        battery = self.rng.randint(12, 100)
        prefix = {"soundbox": "SBX", "edc": "EDC"}.get(kind, "QR")
        self.add("device_health", shop_id=shop_id, device_id=f"{prefix}{self.rng.randrange(10**7, 10**8)}",
                 device_type=kind, battery_level=None if kind == "qr" else battery,
                 network_status=None if kind == "qr" else self.rng.choice(["good", "good", "good", "weak"]),
                 announcement_status="on" if kind == "soundbox" else None,
                 volume_level=self.rng.choice([60, 70, 80, 90]) if kind == "soundbox" else None,
                 monthly_fee_paise={"soundbox": paise(125), "edc": paise(499)}.get(kind),
                 last_seen_at=ts(self.NOW - timedelta(minutes=self.rng.randint(1, 40))),
                 ticket_id=None, status="attention" if kind != "qr" and battery < 20 else "ok")

    def customers(self, shop_id: str, n: int, start: date, opt_rate: float, vpa_rate: float,
                  pinned: tuple[str, ...] = ()) -> list[dict]:
        out, names = [], set()
        for i in range(n):
            if i < len(pinned):
                name = pinned[i]
            else:
                for _ in range(50):
                    name = f"{self.rng.choice(CUSTOMER_FIRST)} {self.rng.choice(CUSTOMER_LAST)}"
                    if name not in names and name not in pinned:
                        break
            names.add(name)
            first, last = name.split(" ", 1)
            phone = f"90000{self.rng.randrange(10000, 99999)}"
            vpa = f"{first.lower()}.{last.lower()}{self.rng.randrange(10, 99)}@ptdemo" \
                if i < len(pinned) or self.rng.random() < vpa_rate else None
            created = start + timedelta(days=self.rng.randint(0, max(1, (self.D - start).days - 40)))
            row = self.add("customers", shop_id=shop_id, name=name, phone=phone, paytm_vpa=vpa,
                           payer_hash=hsh(vpa or phone),
                           whatsapp_opt_in=1 if i < len(pinned) or self.rng.random() < opt_rate else 0,
                           created_at=ts(at(created, 10)))
            churn = None
            if i >= len(pinned) and self.rng.random() < 0.08:
                churn = self.D - timedelta(days=self.rng.randint(32, 70))
            out.append({"row": row, "w": self.rng.lognormvariate(0, 0.8), "from": created, "until": churn})
        return out

    def _shop_minute(self) -> int:
        """Minutes after 07:00 for a sale, with morning and evening rushes (shop open 07:00-22:00)."""
        r = self.rng.random()
        if r < 0.35:
            return int(self.rng.gauss(120, 50)) % 900
        if r < 0.80:
            return int(self.rng.gauss(690, 70)) % 900
        return self.rng.randrange(0, 900)

    # ---------------------------------------------------------------- one merchant, day by day
    def sim_shop(self, p: Persona, idx: int):
        merchant, shop, mid = self.merchant_and_shop(p, idx)
        shop_id = shop["id"]
        code = {"sunita": "SNT", "raju": "RJU"}.get(p.key, f"M{idx:02d}")
        self._paytm_reset(mid, code, idx)
        seg = SEGMENTS[p.segment]
        D, NOW = self.D, self.NOW
        start = D - timedelta(days=config.HISTORY_DAYS)
        since = date.fromisoformat(merchant["paytm_since"])
        span = (D - start).days
        claim_at = at(D, 11, 42)
        demo = p is SUNITA
        catalog = TEMPLATES[CATEGORY_TEMPLATE.get(p.category, "grocery")]

        kind = DEVICE_FOR.get(shop["device_type"])
        if kind:
            self.device(shop_id, kind, silent_hours=p.device_silent_hours)
        soundbox_live = kind == "soundbox" and not p.device_silent_hours

        custs = self.customers(shop_id, 160 if demo else seg["customers"], start, opt_rate=0.7, vpa_rate=0.6,
                               pinned=("Meena Kulkarni", "Arif Shaikh", "Rahul Jadhav") if demo else ())
        pinned_custs = {c["row"]["name"].split()[0]: c["row"] for c in custs[:3]} if demo else {}
        regulars = custs[3:] if demo else custs
        walkins = [hsh(f"walkin-{shop_id}-{i}") for i in range(500)]
        walkin_cum = list(itertools.accumulate(1 / (i + 1) ** 0.6 for i in range(500)))

        # distributors used by this catalog
        dists: dict[str, tuple] = {}
        for key in sorted({i.dist for i in catalog}):
            dt_ = DISTRIBUTOR_TYPES[key]
            names = DISTRIBUTOR_NAMES[key]
            name = names[0] if demo else self.rng.choice(names)
            dists[key] = (dt_, self.add("distributors", shop_id=shop_id, name=name,
                                        phone=f"98500{self.rng.randrange(10000, 99999)}",
                                        paytm_vpa=f"{name.split()[0].lower()}.{key}@ptdemo",
                                        credit_days=dt_.credit_days, visit_days=json.dumps(list(dt_.visit_days)),
                                        created_at=ts(at(start, 9))))

        base_bills = 64.0 if demo else seg["bills"] * self.rng.uniform(0.75, 1.3)
        k_mean = sum(seg["more"] ** j for j in range(6))  # expected picks per bill (1.94 for small shops)
        q_mean = 1.33
        w_total = sum(i.pop for i in catalog)

        def footfall(d: date, close: float) -> float:
            progress = (d - start).days / span
            return base_bills * WEEKDAY[d.weekday()] * (1 + 0.12 * close) * (1 + p.trend * (progress - 0.5))

        def demand(item: Item, d: date) -> float:
            close = festival_closeness(d, config.DIWALI_DATES)
            return footfall(d, close) * k_mean * q_mean * item.pop / w_total * month_factor(item.category, d) \
                * (1 + item.festival_ramp * close)

        def gap(dd) -> int:
            days = sorted(dd.visit_days)
            return max(((days[(i + 1) % len(days)] - days[i]) % 7) or 7 for i in range(len(days)))

        state: dict[str, dict] = {}
        for item in catalog:
            dd, drow = dists[item.dist]
            e = demand(item, D)  # reorder levels as the shop would set them going into the demo day
            reorder = max(2, math.ceil(e * (gap(dd) + 1))) if dd.credit_days or len(dd.visit_days) < 7 \
                else max(2, math.ceil(e * 0.5))
            row = self.add("stock_items", shop_id=shop_id, distributor_id=drow["id"], sku=item.sku, name=item.name,
                           category=item.category, unit=item.unit, pack_size=item.case, batch_no=None,
                           expiry_date=None, shelf_life_days=item.shelf_life, qty_on_hand=0, reorder_level=reorder,
                           unit_cost_paise=paise(item.cost), selling_price_paise=paise(item.selling),
                           mrp_paise=paise(item.mrp), gst_rate_pct=item.gst,
                           gs1_barcode=f"890{self.rng.randrange(10**9, 10**10)}",
                           gs1_datamatrix=None, price_rise_flag=0, missed_scheme_flag=0,
                           created_at=ts(at(start, 9)), updated_at=ts(at(start, 9)))
            state[item.sku] = {"item": item, "row": row, "qty": 0, "cost": item.cost,
                               "batches": [] if item.shelf_life <= PERISHABLE_MAX_SHELF else None,
                               "expiry": None, "batch_no": None}
        states = list(state.values())

        def oil_rate(d: date) -> float:
            rate = OIL_RATE_STEPS[0][1]
            for days_before, r in OIL_RATE_STEPS:
                if (D - d).days < days_before:
                    rate = r
            return rate

        def stock_in(st: dict, qty: int, d: date, dt: datetime, rate: float, ref_type: str, ref_id: str | None):
            item = st["item"]
            st["qty"] += qty
            st["cost"] = rate
            st["batch_no"] = f"{item.sku}-{d:%y%m%d}"
            exp = d + timedelta(days=item.shelf_life)
            if st["batches"] is not None:
                st["batches"].append([qty, exp])
            st["expiry"] = exp
            self.add("stock_movements", stock_item_id=st["row"]["id"], type="IN", ref_type=ref_type, ref_id=ref_id,
                     qty=qty, cost_at_movement_paise=paise(rate), created_at=ts(dt))

        def consume(st: dict, qty: int):
            st["qty"] -= qty
            if st["batches"] is not None:
                left = qty
                while left and st["batches"]:
                    take = min(left, st["batches"][0][0])
                    st["batches"][0][0] -= take
                    left -= take
                    if st["batches"][0][0] == 0:
                        st["batches"].pop(0)

        bill_seq = itertools.count(1)

        def purchase(dd, drow, d: date, lines: list[tuple[dict, int, float]], pending: bool = False):
            n = next(bill_seq)
            dt = at(d, dd.delivery_hour, self.rng.randint(0, 40))
            total = sum(q * paise(r) for _, q, r in lines)
            due = d + timedelta(days=dd.credit_days)
            if pending:
                paid_at, pay_status = None, "unpaid"
            elif dd.credit_days == 0:
                paid_at, pay_status = dt, "paid"
            elif at(due, 10, 30) < NOW:
                paid_at, pay_status = at(due, 10, 30), "paid"
            else:
                paid_at, pay_status = None, "unpaid"
            pb = self.add("purchase_bills", shop_id=shop_id, distributor_id=drow["id"],
                          bill_no=f"{drow['name'][:2].upper()}/{d:%y}/{n:05d}",
                          bill_date=d.isoformat(), total_paise=total, due_date=due.isoformat(),
                          payment_status=pay_status, paid_at=ts(paid_at) if paid_at else None,
                          status="pending_review" if pending else "confirmed",
                          bill_photo_url="/demo/bills/shree-traders-pending.jpg" if pending else None,
                          extracted_items=None, price_rise_flag=0, missed_scheme_flag=0,
                          reviewed_at=None if pending else ts(dt + timedelta(minutes=20)), created_at=ts(dt))
            for st, q, r in lines:
                item = st["item"]
                free = q // 12 if item.scheme == "12+1" and not pending else 0
                self.add("purchase_bill_items", purchase_bill_id=pb["id"], stock_item_id=st["row"]["id"],
                         raw_name=item.name, qty=q, free_qty=free, rate_paise=paise(r),
                         line_total_paise=q * paise(r), scheme_text=item.scheme, unclear=0, unclear_reason=None)
                if not pending:
                    stock_in(st, q + free, d, dt + timedelta(minutes=20), r, "purchase_bill", pb["id"])
            return pb

        # opening stock
        for st in states:
            item = st["item"]
            stock_in(st, max(st["row"]["reorder_level"] * 2, 4), start, at(start, 8),
                     oil_rate(start) if item.sku == "OIL1L" else item.cost, "opening", None)

        # monthly running costs, through ~5 weeks after the demo day
        m = date(start.year, start.month, 1)
        end = D + timedelta(days=40)
        while m <= end:
            for kind_, day, amt in (("rent", 25, seg["rent"]), ("electricity", 10, seg["elec"]),
                                    ("salary", 1, seg["salary"])):
                due = date(m.year, m.month, day)
                if amt and start <= due <= end:
                    amount = amt + (self.rng.randint(-300, 400) if kind_ == "electricity" else 0)
                    self.add("expenses", shop_id=shop_id, kind=kind_, amount_paise=paise(amount),
                             due_date=due.isoformat(), paid_at=ts(at(due, 10)) if due < D else None,
                             created_at=ts(at(due - timedelta(days=5), 9)))
            m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)

        counters = {"khata": 0, "expired": 0}

        def khata_from_sale(cust: dict, bill: dict, t: datetime):
            c = cust["row"]
            amt = bill["amount_paise"]
            entry = self.add("khata_entries", shop_id=shop_id, customer_id=c["id"], bill_id=bill["id"],
                             customer_name=c["name"], customer_phone=c["phone"], amount_paise=amt, status="paid",
                             source="sale", due_date=(t.date() + timedelta(days=7)).isoformat(),
                             reminder_sent_at=None, paytm_link_url=None,
                             whatsapp_sent_at=ts(t + timedelta(minutes=1)) if c["whatsapp_opt_in"] else None,
                             created_at=ts(t))
            counters["khata"] += 1
            # every historical entry is repaid before the demo day (only the pinned ones stay owed)
            delay = self.rng.randint(1, min(20, (D - t.date()).days - 1))
            pay_dt = at(t.date() + timedelta(days=delay), self.rng.randint(9, 20), self.rng.randint(0, 59))
            on_paytm = pay_dt.date() >= since
            reminder_dt = at(t.date() + timedelta(days=7), 10, 15)
            if on_paytm and delay > 7 and reminder_dt < pay_dt:
                link = self.paytm_link(reminder_dt, amt, c["name"], c["phone"])
                entry["reminder_sent_at"] = ts(reminder_dt)
                entry["paytm_link_url"] = link["link_url"]
                if self.rng.random() < 0.7:
                    oid, tid = self.paytm_pay(pay_dt, amt, c["payer_hash"])
                    link["status"], link["updated_at"] = "COMPLETED", ts(pay_dt)
                    self.add("backup_paytm_link_transactions", paytm_link_id=link["paytm_link_id"],
                             paytm_order_id=oid, paytm_txn_id=tid, amount_paise=amt, status="SUCCESS",
                             created_at=ts(pay_dt), source="local_mock")
                    self.add("khata_payments", khata_entry_id=entry["id"], mode="paytm_link", paytm_txn_id=tid,
                             paytm_link_id=link["paytm_link_id"], amount_paise=amt, paid_at=ts(pay_dt))
                    return
                link["status"] = "EXPIRED"
                link["updated_at"] = ts(pay_dt)
            if on_paytm and self.rng.random() < 0.4:
                _, tid = self.paytm_pay(pay_dt, amt, c["payer_hash"])
                self.add("khata_payments", khata_entry_id=entry["id"], mode="paytm_upi", paytm_txn_id=tid,
                         paytm_link_id=None, amount_paise=amt, paid_at=ts(pay_dt))
            else:
                self.add("khata_payments", khata_entry_id=entry["id"], mode="cash", paytm_txn_id=None,
                         paytm_link_id=None, amount_paise=amt, paid_at=ts(pay_dt))

        # ------------------------------------------------ the day loop
        d = start
        while d <= D:
            close = festival_closeness(d, config.DIWALI_DATES)
            quiet = p.going_quiet and (D - d).days <= 21

            # 1. perishables past expiry are written off at opening
            for st in states:
                if not st["batches"]:
                    continue
                dead = sum(q for q, exp in st["batches"] if exp < d)
                if dead:
                    st["batches"] = [b for b in st["batches"] if b[1] >= d]
                    st["qty"] -= dead
                    counters["expired"] += dead
                    self.add("stock_movements", stock_item_id=st["row"]["id"], type="EXPIRED", ref_type="manual",
                             ref_id=None, qty=-dead, cost_at_movement_paise=paise(st["cost"]),
                             created_at=ts(at(d, 6, 0)))

            # 2. deliveries
            for key, (dd, drow) in dists.items():
                if d.weekday() not in dd.visit_days:
                    continue
                pending_skus: set[str] = set()
                if demo and key == "shree" and d == D - timedelta(days=1):
                    # Tuesday's delivery came with two invoices; the one just photographed awaits review
                    pending_skus = self.pending_shree_bill(purchase, dd, drow, d, state)
                daily = len(dd.visit_days) == 7 and dd.credit_days == 0
                lines = []
                for st in states:
                    item = st["item"]
                    if item.dist != key or item.sku in pending_skus:
                        continue
                    e = demand(item, d)
                    rate = oil_rate(d) if item.sku == "OIL1L" else item.cost
                    if daily:
                        need = math.ceil(e * 1.15) - st["qty"]
                        if need > 0:
                            lines.append((st, -(-need // item.case) * item.case if item.case > 1 else need, rate))
                    elif st["qty"] <= e * (gap(dd) + 1):
                        target = e * (gap(dd) + 1) * 2.2
                        cases = max(1, math.ceil((target - st["qty"]) / item.case))
                        lines.append((st, cases * item.case, rate))
                if lines:
                    purchase(dd, drow, d, lines)

            # 3. sales
            n_bills = max(0, round(self.rng.gauss(1, 0.12) * footfall(d, close) * (0.7 if quiet else 1)))
            times = sorted(at(d, 7) + timedelta(minutes=self._shop_minute()) for _ in range(n_bills))
            p_other = seg["other_upi"]
            if d >= since:
                tenure = (d - since).days / max(1, (D - since).days)
                p_paytm = seg["paytm"][0] + (seg["paytm"][1] - seg["paytm"][0]) * tenure
                if quiet:  # going quiet on Paytm = customers moved to a rival app, not to cash
                    p_other += p_paytm * 0.9
                    p_paytm *= 0.1
            else:
                p_paytm = 0.0
            active = [c for c in regulars if c["from"] <= d and (c["until"] is None or d <= c["until"])]
            act_cum = list(itertools.accumulate(c["w"] for c in active))
            weights = [st["item"].pop * month_factor(st["item"].category, d) * (1 + st["item"].festival_ramp * close)
                       if not (demo and d == D and st["item"].sku == "SWEET500") else 0.0 for st in states]
            cum = list(itertools.accumulate(weights))
            for t in times:
                if t >= NOW:
                    break
                cust = None
                if active and self.rng.random() < 0.45:
                    cust = active[bisect.bisect_left(act_cum, self.rng.random() * act_cum[-1])]
                k = 1
                while k < 6 and self.rng.random() < seg["more"]:
                    k += 1
                picked: dict[str, int] = {}
                for _ in range(k):
                    st = states[bisect.bisect_left(cum, self.rng.random() * cum[-1])]
                    if st["qty"] <= 0:
                        continue  # out of stock: a lost sale
                    q = 1
                    while q < st["item"].max_qty and self.rng.random() < 0.3:
                        q += 1
                    sku = st["item"].sku
                    picked[sku] = min(st["qty"], picked.get(sku, 0) + q)
                amount = sum(q * paise(state[s]["item"].selling) for s, q in picked.items())
                if amount == 0:
                    continue

                roll = self.rng.random()
                if cust and roll < seg["khata"] and (D - d).days >= 2:
                    mode, status = "khata", "CREDIT"
                elif roll < p_paytm:
                    mode, status = "paytm_upi", "PAID"
                elif roll < p_paytm + p_other:
                    mode, status = "other_upi", "PAID"
                elif roll < p_paytm + p_other + seg["card"]:
                    mode, status = "card", "PAID"
                else:
                    mode, status = "cash", "PAID"
                if demo and mode == "paytm_upi" and amount == 34000 and abs((t - claim_at).total_seconds()) < 900:
                    mode = "cash"  # keep the fake-payment demo unambiguous
                oid = tid = None
                if mode == "paytm_upi":
                    payer = cust["row"]["payer_hash"] if cust else \
                        walkins[bisect.bisect_left(walkin_cum, self.rng.random() * walkin_cum[-1])]
                    if self.rng.random() < 0.015:
                        self.paytm_pay(t - timedelta(seconds=50), amount, payer, status="FAILED")
                    oid, tid = self.paytm_pay(t, amount, payer)
                    if self.rng.random() < 0.003:  # customer paid twice; the duplicate is refunded
                        doid, dtid = self.paytm_pay(t + timedelta(seconds=40), amount, payer)
                        self.paytm_refund(doid, dtid, t + timedelta(hours=2), amount)
                    if soundbox_live and d >= D - timedelta(days=1):
                        self.add("events", shop_id=shop_id, source="soundbox", type="payment_received",
                                 payload=json.dumps({"amount_paise": amount, "paytm_txn_id": tid, "announced": True}),
                                 occurred_at=ts(t + timedelta(seconds=3)), processed_at=ts(t + timedelta(seconds=4)))
                bill = self.add("bills", shop_id=shop_id, customer_id=cust["row"]["id"] if cust else None,
                                paytm_order_id=oid, paytm_txn_id=tid, amount_paise=amount, payment_mode=mode,
                                status=status, created_at=ts(t))
                for sku, q in picked.items():
                    st = state[sku]
                    rate = paise(st["item"].selling)
                    self.add("bill_items", bill_id=bill["id"], stock_item_id=st["row"]["id"], qty=q,
                             rate_paise=rate, line_total_paise=q * rate)
                    consume(st, q)
                    self.add("stock_movements", stock_item_id=st["row"]["id"], type="OUT", ref_type="sale",
                             ref_id=bill["id"], qty=-q, cost_at_movement_paise=paise(st["cost"]), created_at=ts(t))
                if mode == "khata":
                    khata_from_sale(cust, bill, t)

            # 4. Sunita's night stock count before the demo: pins "Sweets boxes running low: 6 left"
            if demo and d == D - timedelta(days=1):
                st = state["SWEET500"]
                delta = 6 - st["qty"]
                if delta:
                    st["qty"] = 6
                    self.add("stock_movements", stock_item_id=st["row"]["id"], type="ADJUST", ref_type="manual",
                             ref_id=None, qty=delta, cost_at_movement_paise=paise(st["cost"]),
                             created_at=ts(at(d, 21, 30)))
                self.report["sweets_adjust_qty"] = delta
            d += timedelta(days=1)

        for st in states:
            exp = min(b[1] for b in st["batches"]) if st["batches"] else st["expiry"]
            st["row"].update(qty_on_hand=st["qty"], unit_cost_paise=paise(st["cost"]),
                             expiry_date=exp.isoformat() if exp else None, batch_no=st["batch_no"],
                             updated_at=ts(NOW))

        # ------------------------------------------------ story pins
        if demo:
            for name, created, amt, src in (("Meena", at(D - timedelta(days=12), 10, 15), 1200, "voice"),
                                            ("Arif", at(D - timedelta(days=5), 18, 40), 650, "tap"),
                                            ("Rahul", at(D, 9, 10), 450, "voice")):
                c = pinned_custs[name]
                self.add("khata_entries", shop_id=shop_id, customer_id=c["id"], bill_id=None,
                         customer_name=c["name"], customer_phone=c["phone"], amount_paise=paise(amt), status="owed",
                         source=src, due_date=(created.date() + timedelta(days=7)).isoformat(),
                         reminder_sent_at=None, paytm_link_url=None,
                         whatsapp_sent_at=ts(created + timedelta(seconds=30)), created_at=ts(created))
            ev = self.add("events", shop_id=shop_id, source="app", type="payment_claimed",
                          payload=json.dumps({"amount_paise": paise(340), "note": "Customer showed a 'paid' screen"}),
                          occurred_at=ts(claim_at), processed_at=ts(claim_at + timedelta(seconds=20)))
            self.add("fake_payment_alerts", shop_id=shop_id, event_id=ev["id"], paytm_txn_id=None,
                     paytm_order_id=None, amount_paise=paise(340), claimed_at=ts(claim_at),
                     alert_time=ts(claim_at + timedelta(seconds=20)), acknowledged_at=None)
            # net of refunds, i.e. exactly what Paytm settles (the API computes eligibility from settlements)
            last30 = [self.daily_paytm.get(D - timedelta(days=i), [0, 0])[0]
                      - self.daily_refunds.get(D - timedelta(days=i), 0) for i in range(1, 31)]
            self.report.update(sunita_mid=mid, sunita_shop_id=shop_id,
                               sunita_avg_daily_paytm_paise=sum(last30) // 30, expired_units=counters["expired"],
                               khata_from_sales=counters["khata"])
            self.lenders()
        if p is RAJU:
            self.add("events", shop_id=shop_id, source="whatsapp", type="voice_question",
                     payload=json.dumps({"language": "hi", "transcript_en": "Can I get a loan for the mandi?"}),
                     occurred_at=ts(at(D, 9, 30)), processed_at=None)
            self.report.update(raju_shop_id=shop_id, raju_mid=mid, raju_paytm_since=merchant["paytm_since"])
        if "support_question" in p.extra:
            self.add("events", shop_id=shop_id, source="whatsapp", type="support_question",
                     payload=json.dumps({"text": p.extra["support_question"]}),
                     occurred_at=ts(at(D, 10, 5)), processed_at=None)
        self.settlements()

    def pending_shree_bill(self, purchase, dd, drow, d: date, state: dict) -> set[str]:
        """Shree Traders' bill photographed the day before the demo, waiting for review."""
        lines = [(state["OIL1L"], 12, OIL_PENDING_RATE), (state["SWEET500"], 24, 230),
                 (state["TOOR1"], 10, 128), (state["BISFAM"], 48, 32), (state["SUGAR5"], 4, 205)]
        pb = purchase(dd, drow, d, lines, pending=True)
        pb["price_rise_flag"] = 1
        pb["missed_scheme_flag"] = 1
        items = self.t["purchase_bill_items"][-5:]
        for row in items:
            if row["raw_name"] == "Sugar, 5 kg":
                row["unclear"], row["unclear_reason"] = 1, "Quantity unclear: 4?"
        pb["extracted_items"] = json.dumps([
            {"raw_name": r["raw_name"], "qty": r["qty"], "free_qty": r["free_qty"], "rate_paise": r["rate_paise"],
             "confidence": 0.55 if r["unclear"] else 0.96} for r in items])
        self.report["pending_bill_id"] = pb["id"]
        return {st["item"].sku for st, _, _ in lines}

    # ---------------------------------------------------------------- lenders
    def lenders(self):
        avg = self.report["sunita_avg_daily_paytm_paise"]
        # Lender A's top tier sits ₹200/day above Sunita's last-30-day average: the demo's grow nudge.
        tier2 = int(avg + paise(200))
        made = ts(at(self.D - timedelta(days=200), 9))
        self.add("lenders", name="Lender A", apr_pct=24.0, term_days=180,
                 penal_charges="2% a month on the overdue amount", kfs_url="/demo/kfs/lender-a.pdf",
                 criteria=json.dumps({"min_paytm_months": 6, "tiers": [
                     {"min_avg_daily_paise": paise(2500), "max_amount_paise": paise(35000)},
                     {"min_avg_daily_paise": tier2, "max_amount_paise": paise(60000)}]}), created_at=made)
        self.add("lenders", name="Lender B", apr_pct=26.0, term_days=120, penal_charges="₹50 per missed day",
                 kfs_url="/demo/kfs/lender-b.pdf",
                 criteria=json.dumps({"min_paytm_months": 6, "tiers": [
                     {"min_avg_daily_paise": paise(2000), "max_amount_paise": paise(25000)}]}), created_at=made)
        self.add("lenders", name="Lender C", apr_pct=21.0, term_days=365,
                 penal_charges="1.5% a month on the overdue amount", kfs_url="/demo/kfs/lender-c.pdf",
                 criteria=json.dumps({"min_paytm_months": 18, "tiers": [
                     {"min_avg_daily_paise": paise(3000), "max_amount_paise": paise(60000)}]}), created_at=made)
        self.report["lender_a_tier2_min_avg_daily_paise"] = tier2

    # ---------------------------------------------------------------- run
    def run(self, limit: int | None = None, progress=None):
        personas = all_personas(self.rng)[:limit]
        for idx, p in enumerate(personas, start=1):
            self.sim_shop(p, idx)
            self.flush()
            if progress:
                progress(idx, len(personas), p)
        self.report["merchants"] = len(personas)


__all__ = ["Gen", "CountSink", "TABLE_ORDER", "GUPTA", "SHINDE"]
