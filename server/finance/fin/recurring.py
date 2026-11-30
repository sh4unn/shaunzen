"""Automatic payments for the page: debits that come out of Macquarie on a schedule (bills, rates, gyms, subscriptions).

A merchant counts when it has charged on a regular cadence (weekly, fortnightly, monthly or quarterly) at a steady
amount, in at least two different months. A merchant that bills several fixed amounts (Apple, Google) is split by
amount, so each subscription shows on its own line. Groceries, dining out, cash and transfers between your own
accounts are left out: they repeat, but nothing is automatic about them. The one transfer kept is the mortgage: a
debit from the offset that lands in the home loan the same day as a repayment of the same amount.

  items    one per payment: name, category, cadence, latest amount, monthly equivalent, last and next date,
           status ("active", or "missed" when the next charge is overdue by the latest data), "new" when the first
           charge was in the last 45 days, "rose" when the latest charge is more than 5% above the one before,
           "maybe" when there have only been two charges (could be coincidence: two haircuts a month apart)
  monthly  sum of the active items' monthly equivalents
  as_of    the latest Macquarie transaction, which "missed" is judged against (not today, so stale data doesn't
           make everything look cancelled)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from . import categorise, config

# cadence: (label, typical days, low, high, per month)
CADENCES = [("weekly", 7, 5, 9, 52 / 12), ("fortnightly", 14, 12, 16, 26 / 12),
            ("monthly", 30, 26, 35, 1.0), ("quarterly", 91, 84, 98, 1 / 3)]
SKIP = {"Groceries", "Dining out", "Cash withdrawals", config.TRANSFER, config.INCOME}
NEW_DAYS = 45


def _cadence(ds: list[date]):
    gaps = [(b - a).days for a, b in zip(ds, ds[1:])]
    gaps = [g for g in gaps if g > 0]
    if not gaps:
        return None
    g = median(gaps)
    for c in CADENCES:
        _, typ, lo, hi, _ = c
        if lo <= g <= hi:
            # allow a skipped or doubled cycle, but most gaps must sit in the band
            ok = sum(lo <= x <= hi or lo <= x / 2 <= hi for x in gaps)
            return c if ok >= max(1, 0.7 * len(gaps)) else None
    return None


def _steady(amts: list[float]) -> bool:
    m = median(amts)
    return m > 0 and sum(abs(a - m) <= 0.15 * m + 0.5 for a in amts) >= 0.75 * len(amts)


def _name(key: str, desc: str) -> str:
    if key.startswith("TO ACCOUNT"):
        digits = "".join(ch for ch in desc if ch.isdigit())[-4:]
        return f"To account xx{digits}" if digits else "To another account"
    return key.title()


def _item(name, cat, rows, cad, as_of):
    label, typ, lo, hi, per_month = cad
    ds = [d for d, _ in rows]
    amts = [a for _, a in rows]
    last, latest = ds[-1], amts[-1]
    nxt = last + timedelta(days=typ)
    status = "active" if (as_of - last).days <= hi + 4 else "missed"
    recent = amts[-3:]
    return {"name": name, "cat": cat, "cadence": label, "amount": round(latest, 2),
            "monthly": round(median(recent) * per_month, 2), "count": len(rows),
            "first": ds[0].isoformat(), "last": last.isoformat(), "next": nxt.isoformat(), "status": status,
            "new": (as_of - ds[0]).days <= NEW_DAYS,
            "rose": len(amts) >= 2 and amts[-2] > 0 and latest > amts[-2] * 1.05, "maybe": len(rows) == 2}


def build(con, s: dict) -> dict | None:
    if not s.get("bank"):
        return None
    rules = categorise.load_rules(con)
    groups = defaultdict(list)
    last_seen = None
    repaid = {(t["d"], round(abs(t["amount"]), 2)) for t in con.execute(
        "SELECT t.d, t.amount FROM txns t JOIN accounts a ON a.key=t.account WHERE a.kind='loan' AND t.kind='repayment'")}
    for t in con.execute("SELECT t.d, t.amount, t.desc FROM txns t JOIN accounts a ON a.key=t.account "
                         "WHERE a.kind='bank' ORDER BY t.d"):
        d = date.fromisoformat(t["d"])
        last_seen = d if last_seen is None or d > last_seen else last_seen
        if t["amount"] >= 0:
            continue
        cat = categorise.category(t["desc"], t["amount"], rules)
        if cat == config.TRANSFER and (t["d"], round(-t["amount"], 2)) in repaid:
            groups["MORTGAGE REPAYMENT"].append((d, -t["amount"], "Mortgage", t["desc"]))
            continue
        if cat in SKIP:
            continue
        key, _kind = categorise.describe(t["desc"])
        groups[key].append((d, -t["amount"], cat, t["desc"]))
    if last_seen is None:
        return None

    items = []
    for key, rs in groups.items():
        if len({r[0].strftime("%Y-%m") for r in rs}) < 2:
            continue
        name, cat = _name(key, rs[-1][3]), rs[-1][2]
        rows = [(d, a) for d, a, _, _ in rs]
        cad = _cadence([d for d, _ in rows])
        if cad and _steady([a for _, a in rows]):
            items.append(_item(name, cat, rows, cad, last_seen))
            continue
        # several fixed amounts from one merchant (app stores): one line per amount. Needs three charges (two at one
        # price from a shop you visit often is chance), except for entertainment subscriptions.
        by_amt = defaultdict(list)
        for d, a in rows:
            by_amt[round(a, 2)].append((d, a))
        for amt, sub in by_amt.items():
            if len(sub) < (2 if cat == "Entertainment" else 3) or len({d.strftime("%Y-%m") for d, _ in sub}) < 2:
                continue
            cad = _cadence([d for d, _ in sub])
            if cad and cad[0] in ("monthly", "quarterly"):
                items.append(_item(f"{name} ${amt:,.2f}", cat, sub, cad, last_seen))

    items.sort(key=lambda i: (i["status"] != "active", -i["monthly"]))
    return {"as_of": last_seen.isoformat(), "items": items,
            "monthly": round(sum(i["monthly"] for i in items if i["status"] == "active"), 2)}
