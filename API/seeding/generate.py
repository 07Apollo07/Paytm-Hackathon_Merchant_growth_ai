"""Generate every seed row for API/db/schema.sql.

A day-by-day simulation, so the numbers agree with each other:
  * stock_items.qty_on_hand == SUM(stock_movements.qty)
  * every Paytm-paid bill has a matching SUCCESS order + transaction for the same amount
  * settlements (T+1) == that day's SUCCESS Paytm transactions minus refunds
  * khata payments close their entries; only the demo's pinned entries stay owed

Only raw facts are generated. Computed tables (daily_hisaab, pnl_snapshots,
cash_flow_forecasts, credit_health, loan_offers, reorder_drafts) are left empty:
the API's engines fill them, so every rupee on screen comes from code.

Detailed shops: Sunita (kirana: stock, purchase bills, itemised sales, khata) and
Raju (QR vegetable stall: sales only). The other 48 merchants get daily Paytm
settlements, devices and consent for the Paytm console.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from . import config
from .catalog import (CATALOG, DISTRIBUTORS, OIL_PENDING_RATE, OIL_RATE_STEPS,
                      PERISHABLE_MAX_SHELF, Item, festival_closeness, month_factor)
from .personas import (AREAS, CUSTOMER_FIRST, CUSTOMER_LAST, RAJU, SEGMENT_DEVICE,
                       SEGMENT_VOLUME, SUNITA, Persona, all_personas)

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
    # computed by the API, intentionally empty:
    "daily_hisaab", "pnl_snapshots", "cash_flow_forecasts", "credit_health", "loan_offers",
    "reorder_drafts",
]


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
    def __init__(self, seed: int = config.RNG_SEED):
        self.rng = random.Random(seed)
        self._idrng = random.Random(seed ^ 0x5EED)
        self.t: dict[str, list[dict]] = defaultdict(list)
        self.D = config.DEMO_DATE
        self.NOW = datetime.combine(self.D, config.DEMO_TIME, tzinfo=IST)
        self.daily_paytm: dict[tuple[str, date], list[int]] = defaultdict(lambda: [0, 0])
        self.daily_refunds: dict[tuple[str, date], int] = defaultdict(int)
        self._txn_ids: set[str] = set()
        self._order_seq: dict[str, int] = defaultdict(int)
        self.report: dict[str, object] = {}

    # ---------------------------------------------------------------- helpers
    def uid(self) -> str:
        return str(uuid.UUID(int=self._idrng.getrandbits(128), version=4))

    def add(self, table: str, **row) -> dict:
        row = {"id": self.uid(), **row}
        self.t[table].append(row)
        return row

    # ---------------------------------------------------------------- Paytm mock
    def paytm_pay(self, mid: str, code: str, dt: datetime, amount_paise: int, payer_hash: str | None,
                  status: str = "SUCCESS", mode: str = "UPI") -> tuple[str, str]:
        """Record one Paytm order + transaction (what Paytm would hold). Returns (order_id, txn_id)."""
        self._order_seq[code] += 1
        order_id = f"ORD{dt:%Y%m%d}{code}{self._order_seq[code]:06d}"
        while True:
            txn_id = f"{dt:%Y%m%d}{self.rng.randrange(10**13, 10**14)}"
            if txn_id not in self._txn_ids:
                self._txn_ids.add(txn_id)
                break
        done = dt + timedelta(seconds=self.rng.randint(2, 9))
        self.add("backup_paytm_orders", paytm_order_id=order_id, paytm_mid=mid, paytm_txn_id=txn_id,
                 amount_paise=amount_paise, currency="INR", payment_mode=mode,
                 status="SUCCESS" if status == "SUCCESS" else "FAILED", txn_token=None,
                 created_at=ts(dt), updated_at=ts(done), source="local_mock")
        resp = ({"STATUS": "TXN_SUCCESS", "RESPCODE": "01", "RESPMSG": "Txn Success"} if status == "SUCCESS"
                else {"STATUS": "TXN_FAILURE", "RESPCODE": "227", "RESPMSG": "Payment declined by bank"})
        self.add("backup_paytm_transactions", paytm_txn_id=txn_id, paytm_order_id=order_id, paytm_mid=mid,
                 amount_paise=amount_paise, payment_mode=mode, payer_hash=payer_hash, status=status,
                 txn_token=None, response_json=json.dumps(resp), created_at=ts(dt), updated_at=ts(done),
                 source="local_mock")
        if status == "SUCCESS":
            bucket = self.daily_paytm[(mid, dt.date())]
            bucket[0] += amount_paise
            bucket[1] += 1
        return order_id, txn_id

    def paytm_refund(self, mid: str, order_id: str, txn_id: str, dt: datetime, amount_paise: int):
        self.add("backup_paytm_refunds", paytm_ref_id=f"REF{dt:%Y%m%d%H%M%S}{self.rng.randrange(1000, 9999)}",
                 paytm_order_id=order_id, paytm_txn_id=txn_id, amount_paise=amount_paise,
                 preferred_destination="TO_SOURCE", status="SUCCESS", failure_reason=None,
                 created_at=ts(dt), updated_at=ts(dt + timedelta(minutes=3)), source="local_mock")
        self.daily_refunds[(mid, dt.date())] += amount_paise

    def paytm_link(self, mid: str, dt: datetime, amount_paise: int, name: str, phone: str | None) -> dict:
        link_id = str(self.rng.randrange(10**11, 10**12))
        return self.add("backup_paytm_payment_links", paytm_link_id=link_id, paytm_mid=mid,
                        link_url=f"https://paytm.me/demo/{link_id}", customer_name=name, customer_email=None,
                        customer_phone=phone, amount_paise=amount_paise,
                        expiry_time=ts(dt + timedelta(days=7)), status="ACTIVE",
                        created_at=ts(dt), updated_at=ts(dt), source="local_mock")

    def settlements(self):
        for (mid, d), (amt, cnt) in sorted(self.daily_paytm.items()):
            settle = d + timedelta(days=1)
            if settle > self.D:
                continue
            net = amt - self.daily_refunds.get((mid, d), 0)
            self.add("backup_paytm_settlements", paytm_settlement_id=f"STL{mid[-8:]}{d:%Y%m%d}",
                     paytm_mid=mid, settled_date=settle.isoformat(), summary_type="transaction_list",
                     total_amount_paise=net, txn_count=cnt, file_url=None,
                     created_at=ts(at(settle, 9, 30)), source="local_mock")

    # ---------------------------------------------------------------- merchants
    def merchant_and_shop(self, p: Persona, idx: int) -> tuple[dict, dict, str]:
        since = minus_months(self.D, p.paytm_months)
        letters = "".join(ch for ch in p.shop.title() if ch.isalpha())[:8]
        mid = f"{letters}{self.rng.randrange(10**11, 10**12)}"
        m = self.add("merchants", name=p.person, phone=f"98000{idx:05d}", paytm_mid=mid,
                     paytm_since=since.isoformat(), segment=p.segment, language=p.language, demo_mode=1,
                     consent_status="granted", created_at=ts(at(since, 10)))
        lat, lng, pin = AREAS[p.area]
        s = self.add("shops", merchant_id=m["id"], name=p.shop, category=p.category,
                     device_type=SEGMENT_DEVICE[p.segment], address=f"Shop {idx}, {p.area}, Pune",
                     area=p.area, city="Pune", pincode=pin,
                     lat=round(lat + self.rng.uniform(-0.006, 0.006), 5),
                     lng=round(lng + self.rng.uniform(-0.006, 0.006), 5),
                     gstin=p.gstin, created_at=ts(at(since, 10)))
        scopes = ["payments", "khata", "credit"] + (["seasonal", "location"] if p is SUNITA else [])
        for scope in scopes:
            self.add("consent_records", merchant_id=m["id"], scope=scope, granted_at=ts(at(since, 10, 5)),
                     revoked_at=None, version="v1")
        self.add("backup_paytm_qr_codes", paytm_qr_id=f"QR{mid[-10:]}", paytm_mid=mid, paytm_order_id=None,
                 amount_paise=None, type="STATIC", status="ACTIVE", qr_image_url=None,
                 created_at=ts(at(since, 10)), source="local_mock")
        return m, s, mid

    def device(self, p: Persona, shop_id: str, kind: str, silent_hours: int | None = None):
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
        self.add("device_health", shop_id=shop_id,
                 device_id=f"{'SBX' if kind == 'soundbox' else 'EDC' if kind == 'edc' else 'QR'}"
                           f"{self.rng.randrange(10**7, 10**8)}",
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
                while True:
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

    # ---------------------------------------------------------------- Sunita
    def sim_kirana(self, p: Persona, idx: int):
        merchant, shop, mid = self.merchant_and_shop(p, idx)
        shop_id, code = shop["id"], "SNT"
        start = date.fromisoformat(merchant["paytm_since"])
        D, NOW = self.D, self.NOW
        span = (D - start).days
        claim_at = at(D, 11, 42)

        self.device(p, shop_id, "soundbox")
        custs = self.customers(shop_id, 160, start, opt_rate=0.7, vpa_rate=0.6,
                               pinned=("Meena Kulkarni", "Arif Shaikh", "Rahul Jadhav"))
        by_name = {c["row"]["name"].split()[0]: c["row"] for c in custs[:3]}
        walkins = [hsh(f"walkin-{shop_id}-{i}") for i in range(500)]
        walkin_w = [1 / (i + 1) ** 0.6 for i in range(500)]

        dists = {}
        for dd in DISTRIBUTORS:
            dists[dd.key] = (dd, self.add("distributors", shop_id=shop_id, name=dd.name,
                                          phone=f"98500{self.rng.randrange(10000, 99999)}",
                                          paytm_vpa=f"{dd.key}.traders@ptdemo", credit_days=dd.credit_days,
                                          visit_days=json.dumps(list(dd.visit_days)), created_at=ts(at(start, 9))))

        base_bills = 64.0
        k_mean, q_mean = 1.94, 1.33
        w_total = sum(i.pop for i in CATALOG)

        def demand(item: Item, d: date) -> float:
            close = festival_closeness(d, config.DIWALI_DATES)
            footfall = base_bills * WEEKDAY[d.weekday()] * (1 + 0.12 * close)
            return footfall * k_mean * q_mean * item.pop / w_total * month_factor(item.category, d) \
                * (1 + item.festival_ramp * close)

        def gap(dd) -> int:
            days = sorted(dd.visit_days)
            return max(((days[(i + 1) % len(days)] - days[i]) % 7) or 7 for i in range(len(days)))

        state: dict[str, dict] = {}
        for item in CATALOG:
            dd, drow = dists[item.dist]
            e = demand(item, D)  # reorder levels as the shop would set them going into Diwali
            reorder = max(2, math.ceil(e * (gap(dd) + 1))) if item.dist != "dairy" else max(2, math.ceil(e * 0.5))
            row = self.add("stock_items", shop_id=shop_id, distributor_id=drow["id"], sku=item.sku, name=item.name,
                           category=item.category, unit=item.unit, pack_size=item.case, batch_no=None,
                           expiry_date=None, shelf_life_days=item.shelf_life, qty_on_hand=0, reorder_level=reorder,
                           unit_cost_paise=paise(item.cost), selling_price_paise=paise(item.selling),
                           mrp_paise=paise(item.mrp), gst_rate_pct=item.gst,
                           gs1_barcode=f"890{self.rng.randrange(10**9, 10**10)}",
                           gs1_datamatrix=None, price_rise_flag=0, missed_scheme_flag=0,
                           created_at=ts(at(start, 9)), updated_at=ts(at(start, 9)))
            perishable = item.shelf_life <= PERISHABLE_MAX_SHELF
            state[item.sku] = {"item": item, "row": row, "qty": 0, "cost": item.cost,
                               "batches": [] if perishable else None, "expiry": None, "batch_no": None}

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

        bill_seq = 0

        def purchase(dd, drow, d: date, lines: list[tuple[dict, int, float]], pending: bool = False):
            nonlocal bill_seq
            bill_seq += 1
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
                          bill_no=f"{dd.name.split()[0][:2].upper()}/{d:%y}/{bill_seq:04d}",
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
        for st in state.values():
            item = st["item"]
            qty = max(st["row"]["reorder_level"] * 2, 4)
            stock_in(st, qty, start, at(start, 8), item.cost if item.sku != "OIL1L" else oil_rate(start),
                     "opening", None)

        # monthly expenses: rent 25th, electricity 10th, helper salary 1st (through ~5 weeks after demo)
        m = date(start.year, start.month, 1)
        end = D + timedelta(days=40)
        while m <= end:
            for kind, day, amt in (("rent", 25, 15000), ("electricity", 10, 2600), ("salary", 1, 8000)):
                due = date(m.year, m.month, day)
                if start <= due <= end:
                    amount = amt + (self.rng.randint(-300, 400) if kind == "electricity" else 0)
                    self.add("expenses", shop_id=shop_id, kind=kind, amount_paise=paise(amount),
                             due_date=due.isoformat(), paid_at=ts(at(due, 10)) if due < D else None,
                             created_at=ts(at(due - timedelta(days=5), 9)))
            m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)

        khata_counts = {"sale": 0}
        expired_units = 0

        def khata_from_sale(cust: dict, bill: dict, t: datetime):
            c = cust["row"]
            amt = bill["amount_paise"]
            entry = self.add("khata_entries", shop_id=shop_id, customer_id=c["id"], bill_id=bill["id"],
                             customer_name=c["name"], customer_phone=c["phone"], amount_paise=amt, status="paid",
                             source="sale", due_date=(t.date() + timedelta(days=7)).isoformat(),
                             reminder_sent_at=None, paytm_link_url=None,
                             whatsapp_sent_at=ts(t + timedelta(minutes=1)) if c["whatsapp_opt_in"] else None,
                             created_at=ts(t))
            khata_counts["sale"] += 1
            # every historical entry is repaid before the demo day (only the pinned three stay owed)
            delay = self.rng.randint(1, min(20, (D - t.date()).days - 1))
            pay_dt = at(t.date() + timedelta(days=delay), self.rng.randint(9, 20), self.rng.randint(0, 59))
            reminder_dt = at(t.date() + timedelta(days=7), 10, 15)
            if delay > 7 and reminder_dt < pay_dt:
                link = self.paytm_link(mid, reminder_dt, amt, c["name"], c["phone"])
                entry["reminder_sent_at"] = ts(reminder_dt)
                entry["paytm_link_url"] = link["link_url"]
                if self.rng.random() < 0.7:
                    oid, tid = self.paytm_pay(mid, code, pay_dt, amt, c["payer_hash"])
                    link["status"], link["updated_at"] = "COMPLETED", ts(pay_dt)
                    self.add("backup_paytm_link_transactions", paytm_link_id=link["paytm_link_id"],
                             paytm_order_id=oid, paytm_txn_id=tid, amount_paise=amt, status="SUCCESS",
                             created_at=ts(pay_dt), source="local_mock")
                    self.add("khata_payments", khata_entry_id=entry["id"], mode="paytm_link", paytm_txn_id=tid,
                             paytm_link_id=link["paytm_link_id"], amount_paise=amt, paid_at=ts(pay_dt))
                    return
                link["status"] = "EXPIRED" if reminder_dt + timedelta(days=7) < NOW else "CANCELLED"
                link["updated_at"] = ts(pay_dt)
            if self.rng.random() < 0.4:
                _, tid = self.paytm_pay(mid, code, pay_dt, amt, c["payer_hash"])
                self.add("khata_payments", khata_entry_id=entry["id"], mode="paytm_upi", paytm_txn_id=tid,
                         paytm_link_id=None, amount_paise=amt, paid_at=ts(pay_dt))
            else:
                self.add("khata_payments", khata_entry_id=entry["id"], mode="cash", paytm_txn_id=None,
                         paytm_link_id=None, amount_paise=amt, paid_at=ts(pay_dt))

        # ------------------------------------------------ the day loop
        d = start
        while d <= D:
            close = festival_closeness(d, config.DIWALI_DATES)
            progress = (d - start).days / span

            # 1. perishables past expiry are written off at opening
            for st in state.values():
                if st["batches"] is None:
                    continue
                dead = sum(q for q, exp in st["batches"] if exp < d)
                if dead:
                    st["batches"] = [b for b in st["batches"] if b[1] >= d]
                    st["qty"] -= dead
                    expired_units += dead
                    self.add("stock_movements", stock_item_id=st["row"]["id"], type="EXPIRED", ref_type="manual",
                             ref_id=None, qty=-dead, cost_at_movement_paise=paise(st["cost"]),
                             created_at=ts(at(d, 6, 0)))

            # 2. deliveries
            for key, (dd, drow) in dists.items():
                if d.weekday() not in dd.visit_days:
                    continue
                pending_skus: set[str] = set()
                if key == "shree" and d == D - timedelta(days=1):
                    # Tuesday's delivery came with two invoices; the one just photographed awaits review
                    pending_skus = self.pending_shree_bill(purchase, dd, drow, d, state)
                lines = []
                for st in state.values():
                    item = st["item"]
                    if item.dist != key or item.sku in pending_skus:
                        continue
                    e = demand(item, d)
                    rate = oil_rate(d) if item.sku == "OIL1L" else item.cost
                    if key == "dairy":
                        need = math.ceil(e * 1.15) - st["qty"]
                        if need > 0:
                            lines.append((st, need, rate))
                    elif st["qty"] <= e * (gap(dd) + 1):
                        target = e * (gap(dd) + 1) * 2.2
                        cases = max(1, math.ceil((target - st["qty"]) / item.case))
                        lines.append((st, cases * item.case, rate))
                if lines:
                    purchase(dd, drow, d, lines)

            # 3. sales
            n_bills = max(0, round(self.rng.gauss(1, 0.12) * base_bills * WEEKDAY[d.weekday()]
                                   * (1 + 0.12 * close) * (1 + p.trend * (progress - 0.5))))
            times = sorted(at(d, 7) + timedelta(minutes=self._shop_minute()) for _ in range(n_bills))
            p_paytm = 0.66 + 0.08 * progress
            active = [c for c in custs[3:] if c["from"] <= d and (c["until"] is None or d <= c["until"])]
            act_w = [c["w"] for c in active]
            for t in times:
                if t >= NOW:
                    break
                cust = self.rng.choices(active, act_w)[0] if active and self.rng.random() < 0.45 else None
                k = 1
                while k < 5 and self.rng.random() < 0.5:
                    k += 1
                cands = [st for st in state.values()
                         if st["qty"] > 0 and not (d == D and st["item"].sku == "SWEET500")]
                weights = [st["item"].pop * month_factor(st["item"].category, d)
                           * (1 + st["item"].festival_ramp * close) for st in cands]
                picked: dict[str, int] = {}
                for _ in range(k):
                    st = self.rng.choices(cands, weights)[0]
                    q = 1
                    while q < st["item"].max_qty and self.rng.random() < 0.3:
                        q += 1
                    picked[st["item"].sku] = min(st["qty"], picked.get(st["item"].sku, 0) + q)
                amount = sum(q * paise(state[s]["item"].selling) for s, q in picked.items())
                if amount == 0:
                    continue

                roll = self.rng.random()
                if cust and roll < 0.035 and (D - d).days >= 2:
                    mode, status = "khata", "CREDIT"
                elif roll < p_paytm:
                    mode, status = "paytm_upi", "PAID"
                elif roll < p_paytm + 0.04:
                    mode, status = "other_upi", "PAID"
                else:
                    mode, status = "cash", "PAID"
                if mode == "paytm_upi" and amount == 34000 and abs((t - claim_at).total_seconds()) < 900:
                    mode = "cash"  # keep the fake-payment demo unambiguous
                oid = tid = None
                if mode == "paytm_upi":
                    payer = cust["row"]["payer_hash"] if cust else self.rng.choices(walkins, walkin_w)[0]
                    if self.rng.random() < 0.015:
                        self.paytm_pay(mid, code, t - timedelta(seconds=50), amount, payer, status="FAILED")
                    oid, tid = self.paytm_pay(mid, code, t, amount, payer)
                    if self.rng.random() < 0.003:  # customer paid twice; the duplicate is refunded
                        doid, dtid = self.paytm_pay(mid, code, t + timedelta(seconds=40), amount, payer)
                        self.paytm_refund(mid, doid, dtid, t + timedelta(hours=2), amount)
                    if d >= D - timedelta(days=1):
                        self.add("events", shop_id=shop_id, source="soundbox", type="payment_received",
                                 payload=json.dumps({"amount_paise": amount, "paytm_txn_id": tid,
                                                     "announced": True}),
                                 occurred_at=ts(t + timedelta(seconds=3)),
                                 processed_at=ts(t + timedelta(seconds=4)))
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
                             ref_id=bill["id"], qty=-q, cost_at_movement_paise=paise(st["cost"]),
                             created_at=ts(t))
                if mode == "khata":
                    khata_from_sale(cust, bill, t)

            # 4. night stock count the day before the demo: pins "Sweets boxes running low: 6 left"
            if d == D - timedelta(days=1):
                st = state["SWEET500"]
                delta = 6 - st["qty"]
                if delta:
                    st["qty"] = 6
                    self.add("stock_movements", stock_item_id=st["row"]["id"], type="ADJUST", ref_type="manual",
                             ref_id=None, qty=delta, cost_at_movement_paise=paise(st["cost"]),
                             created_at=ts(at(d, 21, 30)))
                self.report["sweets_adjust_qty"] = delta
            d += timedelta(days=1)

        # ------------------------------------------------ pinned demo state on the demo day
        meena, arif, rahul = by_name["Meena"], by_name["Arif"], by_name["Rahul"]
        for c, created, amt, src in ((meena, at(D - timedelta(days=12), 10, 15), 1200, "voice"),
                                     (arif, at(D - timedelta(days=5), 18, 40), 650, "tap"),
                                     (rahul, at(D, 9, 10), 450, "voice")):
            self.add("khata_entries", shop_id=shop_id, customer_id=c["id"], bill_id=None, customer_name=c["name"],
                     customer_phone=c["phone"], amount_paise=paise(amt), status="owed", source=src,
                     due_date=(created.date() + timedelta(days=7)).isoformat(), reminder_sent_at=None,
                     paytm_link_url=None, whatsapp_sent_at=ts(created + timedelta(seconds=30)),
                     created_at=ts(created))

        ev = self.add("events", shop_id=shop_id, source="app", type="payment_claimed",
                      payload=json.dumps({"amount_paise": paise(340), "note": "Customer showed a 'paid' screen"}),
                      occurred_at=ts(claim_at), processed_at=ts(claim_at + timedelta(seconds=20)))
        self.add("fake_payment_alerts", shop_id=shop_id, event_id=ev["id"], paytm_txn_id=None, paytm_order_id=None,
                 amount_paise=paise(340), claimed_at=ts(claim_at), alert_time=ts(claim_at + timedelta(seconds=20)),
                 acknowledged_at=None)

        for st in state.values():
            r = st["row"]
            exp = min(b[1] for b in st["batches"]) if st["batches"] else st["expiry"]
            r.update(qty_on_hand=st["qty"], unit_cost_paise=paise(st["cost"]),
                     expiry_date=exp.isoformat() if exp else None, batch_no=st["batch_no"], updated_at=ts(NOW))

        # net of refunds, i.e. exactly what Paytm settles (the API computes eligibility from settlements)
        last30 = [self.daily_paytm.get((mid, D - timedelta(days=i)), [0, 0])[0]
                  - self.daily_refunds.get((mid, D - timedelta(days=i)), 0) for i in range(1, 31)]
        self.report.update(sunita_mid=mid, sunita_shop_id=shop_id, sunita_avg_daily_paytm_paise=sum(last30) // 30,
                           expired_units=expired_units, khata_from_sales=khata_counts["sale"])

    def pending_shree_bill(self, purchase, dd, drow, d: date, state: dict) -> set[str]:
        """Shree Traders' bill photographed the day before the demo, waiting for review."""
        lines = [(state["OIL1L"], 12, OIL_PENDING_RATE), (state["SWEET500"], 24, 230),
                 (state["TOOR1"], 10, 128), (state["BISFAM"], 48, 32), (state["SUGAR5"], 4, 205)]
        pb = purchase(dd, drow, d, lines, pending=True)
        pb["price_rise_flag"] = 1
        pb["missed_scheme_flag"] = 1
        items = self.t["purchase_bill_items"]
        for row in items[-5:]:
            if row["raw_name"] == "Sugar, 5 kg":
                row["unclear"], row["unclear_reason"] = 1, "Quantity unclear: 4?"
        pb["extracted_items"] = json.dumps([
            {"raw_name": r["raw_name"], "qty": r["qty"], "free_qty": r["free_qty"], "rate_paise": r["rate_paise"],
             "confidence": 0.55 if r["unclear"] else 0.96} for r in items[-5:]])
        self.report["pending_bill_id"] = pb["id"]
        return {st["item"].sku for st, _, _ in lines}

    def _shop_minute(self) -> int:
        """Minutes after 07:00 for a sale, with morning and evening rushes (shop open 07:00-22:00)."""
        r = self.rng.random()
        if r < 0.35:
            return int(self.rng.gauss(120, 50)) % 900          # ~09:00
        if r < 0.80:
            return int(self.rng.gauss(690, 70)) % 900          # ~18:30
        return self.rng.randrange(0, 900)

    # ---------------------------------------------------------------- Raju
    def sim_stall(self, p: Persona, idx: int):
        merchant, shop, mid = self.merchant_and_shop(p, idx)
        shop_id, code = shop["id"], "RJU"
        start = date.fromisoformat(merchant["paytm_since"])
        span = (self.D - start).days
        self.device(p, shop_id, "qr")
        custs = self.customers(shop_id, 30, start, opt_rate=0.5, vpa_rate=0.7)
        walkins = [hsh(f"walkin-{shop_id}-{i}") for i in range(300)]
        d = start
        while d <= self.D:
            progress = (d - start).days / span
            n = max(0, round(self.rng.gauss(1, 0.15) * 58 * WEEKDAY[d.weekday()] * (1 + p.trend * (progress - 0.5))))
            p_paytm = 0.50 + 0.12 * progress
            for _ in range(n):
                minute = self.rng.choice([self.rng.randrange(0, 270), self.rng.randrange(540, 840)])  # 7-11:30, 16-21
                t = at(d, 7) + timedelta(minutes=minute)
                if t >= self.NOW:
                    continue
                amount = paise(max(10, min(400, round(self.rng.lognormvariate(math.log(60), 0.6) / 5) * 5)))
                cust = self.rng.choice(custs) if self.rng.random() < 0.25 else None
                roll = self.rng.random()
                mode = "paytm_upi" if roll < p_paytm else "other_upi" if roll < p_paytm + 0.03 else "cash"
                oid = tid = None
                if mode == "paytm_upi":
                    payer = cust["row"]["payer_hash"] if cust else self.rng.choice(walkins)
                    oid, tid = self.paytm_pay(mid, code, t, amount, payer)
                self.add("bills", shop_id=shop_id, customer_id=cust["row"]["id"] if cust else None,
                         paytm_order_id=oid, paytm_txn_id=tid, amount_paise=amount, payment_mode=mode,
                         status="PAID", created_at=ts(t))
            d += timedelta(days=1)
        self.add("events", shop_id=shop_id, source="whatsapp", type="voice_question",
                 payload=json.dumps({"language": "hi", "transcript_en": "Can I get a loan for the mandi?"}),
                 occurred_at=ts(at(self.D, 9, 30)), processed_at=None)
        self.report.update(raju_shop_id=shop_id, raju_mid=mid, raju_paytm_since=merchant["paytm_since"])

    # ---------------------------------------------------------------- the other 48
    def sim_console_merchant(self, p: Persona, idx: int):
        merchant, shop, mid = self.merchant_and_shop(p, idx)
        shop_id = shop["id"]
        kind = {"soundbox": "soundbox", "edc": "edc", "multi": "edc", "qr": "qr"}.get(shop["device_type"])
        if kind:
            self.device(p, shop_id, kind, silent_hours=p.device_silent_hours)
        mean, ticket = SEGMENT_VOLUME[p.segment]
        mean *= self.rng.uniform(0.6, 1.5)
        start = max(date.fromisoformat(merchant["paytm_since"]),
                    self.D - timedelta(days=config.CONSOLE_HISTORY_DAYS))
        span = max(1, (self.D - start).days)
        d = start
        while d < self.D:
            progress = (d - start).days / span
            vol = mean * WEEKDAY[d.weekday()] * (1 + p.trend * (progress - 0.5)) * self.rng.lognormvariate(0, 0.15)
            if p.going_quiet and (self.D - d).days <= 21:
                vol *= max(0.05, ((self.D - d).days - 3) / 18) * 0.5
            count = max(0, round(vol / ticket))
            if count:
                bucket = self.daily_paytm[(mid, d)]
                bucket[0] += paise(round(vol))
                bucket[1] += count
            d += timedelta(days=1)
        if "support_question" in p.extra:
            self.add("events", shop_id=shop_id, source="whatsapp", type="support_question",
                     payload=json.dumps({"text": p.extra["support_question"]}),
                     occurred_at=ts(at(self.D, 10, 5)), processed_at=None)

    # ---------------------------------------------------------------- lenders
    def lenders(self):
        avg = self.report["sunita_avg_daily_paytm_paise"]
        # Lender A's top tier sits ₹200/day above Sunita's last-30-day average: the demo's grow nudge.
        tier2 = int(avg + paise(200))
        self.add("lenders", name="Lender A", apr_pct=24.0, term_days=180,
                 penal_charges="2% a month on the overdue amount", kfs_url="/demo/kfs/lender-a.pdf",
                 criteria=json.dumps({"min_paytm_months": 6, "tiers": [
                     {"min_avg_daily_paise": paise(2500), "max_amount_paise": paise(35000)},
                     {"min_avg_daily_paise": tier2, "max_amount_paise": paise(60000)}]}),
                 created_at=ts(at(self.D - timedelta(days=200), 9)))
        self.add("lenders", name="Lender B", apr_pct=26.0, term_days=120,
                 penal_charges="₹50 per missed day", kfs_url="/demo/kfs/lender-b.pdf",
                 criteria=json.dumps({"min_paytm_months": 6, "tiers": [
                     {"min_avg_daily_paise": paise(2000), "max_amount_paise": paise(25000)}]}),
                 created_at=ts(at(self.D - timedelta(days=200), 9)))
        self.add("lenders", name="Lender C", apr_pct=21.0, term_days=365,
                 penal_charges="1.5% a month on the overdue amount", kfs_url="/demo/kfs/lender-c.pdf",
                 criteria=json.dumps({"min_paytm_months": 18, "tiers": [
                     {"min_avg_daily_paise": paise(3000), "max_amount_paise": paise(60000)}]}),
                 created_at=ts(at(self.D - timedelta(days=200), 9)))
        self.report["lender_a_tier2_min_avg_daily_paise"] = tier2

    # ---------------------------------------------------------------- run
    def run(self) -> dict[str, list[dict]]:
        personas = all_personas(self.rng)
        for idx, p in enumerate(personas, start=1):
            if p is SUNITA:
                self.sim_kirana(p, idx)
            elif p is RAJU:
                self.sim_stall(p, idx)
            else:
                self.sim_console_merchant(p, idx)
        self.lenders()
        self.settlements()
        return {name: self.t.get(name, []) for name in TABLE_ORDER}


def build(seed: int = config.RNG_SEED) -> tuple[dict[str, list[dict]], dict]:
    g = Gen(seed)
    data = g.run()
    return data, g.report
