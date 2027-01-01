"""Spending categories for Macquarie transactions.

Each description becomes a key:
  merchant  "WOOLWORTHS DRAYTON" (card purchases, BPAY billers): your choice, else your choice for its other branches, else
            built-in rule, else Claude suggests, you confirm
  payee     "TO <name>" / "FROM <name>" (money to or from a person): never sent to Claude; you choose on the page
  transfer  between your own accounts, loan repayments: not spending
  income    interest and the like
Claude only ever sees merchant keys: no amounts, dates, balances, account numbers or people's names.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import config

SPEND = config.SPEND_CATEGORIES
BUILTIN = [  # (names in the merchant key, category). Generic chains and words only; the first match wins.
    # A name matches from the start of a word ("WATER" doesn't match "TWINWATER"); a trailing space means the whole word.
    (("CASH WITHDRAWAL", "ATM "), "Cash withdrawals"),
    (("BAYWASH", "CAR WASH", "WASH DEPOT"), "Transport"),
    (("PYPL PAYIN", "ZIPPAY", "ZIPMONEY", "ZIP PAY", "AFTERPAY", "HUMM ", "KLARNA"), "Buy now, pay later"),
    (("WOOLWORTHS", "COLES ", "ALDI ", "IGA ", "HARRIS FARM", "FOODWORKS", "FOODWO"), "Groceries"),
    (("NOVOTEL", "IBIS ", "MERCURE", "RYDGES", "HILTON", "MARRIOTT", "MANTRA ", "MOTEL", "HOTELS.COM"), "Travel"),
    (("UBER EATS", "UBER *EATS", "MENULOG", "DOORDASH", "GUZMAN", "GYG", "MCDONALD", "KFC", "SUBWAY", "HUNGRY JACK", "DOMINO",
      "CAFE", "COFFEE", "BAKERY", "BAKEHOUSE", "ZARRAFFA", "STARBUCKS", "SUSHI", "PIZZA", "BURGER", "KEBAB", "HJS", "HJ S"), "Dining out"),
    (("HOTEL", "TAVERN", "BREWING", "BREWERY", "BWS ", "DAN MURPHY", "LIQUORLAND", "BOTTLEMART"), "Dining out"),   # pubs and bottle shops
    (("SHELL ", "AMPOL", "CALTEX", "ELEVEN ", "BP ", "UNITED PETROL", "PETROLEUM", "PEARL ENERGY", "REDDY EXPRESS", "CHEVRON",
      "PUMP ", "FUELS "), "Dining out"),   # servos: snacks, not fuel
    (("TRANSLINK", "GO CARD", "LINKT", "UBER TRIP", "UBER *TRIP", "PARKING", "TESLA", "EVIE NETWORKS", "CHARGEFOX"), "Transport"),
    (("SPOTIFY", "NETFLIX", "STAN.COM", "DISNEY", "YOUTUBE", "APPLE.COM", "BINGE", "KAYO", "CINEMA", "EVENT ", "SEA LIFE"), "Entertainment"),
    (("CHIPMUNKS", "PLAY CENTRE", "PLAYCENTRE"), "Family"),
    (("CHEMIST", "PHARMACY", "PRICELINE", "PHYSIO", "DENTAL", "MEDICAL", "GYM", "FITNESS", "HYROX", "BARBER"), "Health & fitness"),
    (("KMART", "BUNNINGS", "JB HI", "AMAZON", "TARGET ", "BIG W ", "OFFICEWORKS", "IKEA", "SYDNEY TOOLS", "MYER ", "DAVID JONES",
      "BIKES", "REBEL ", "ANACONDA", "EBAY"), "Shopping"),
    (("ORIGIN ", "AGL ", "ENERGEX", "ENERGY", "TELSTRA", "OPTUS", "VODAFONE", "AUSSIE BROADBAND", "COUNCIL", "URBAN UTILITIES",
      "WATER ", "INSURANCE", "BUPA", "MEDIBANK", "NRMA", "RACQ", "RATES ", "DEFT ", "SUPERLOOP", "STARLINK"), "Utilities"),
    (("QANTAS", "VIRGIN AUS", "JETSTAR", "AIRBNB", "BOOKING.COM", "EXPEDIA"), "Travel"),
]
_BUILTIN = [(re.compile(r"(?<![A-Z])(?:" + "|".join(re.escape(n.rstrip()) + (r"(?![A-Z])" if n.endswith(" ") else "") for n in names) + ")"), cat)
            for names, cat in BUILTIN]
STATES = {"QL", "QLD", "NS", "NSW", "VI", "VIC", "SA", "WA", "TA", "TAS", "NT", "ACT", "AU", "AUS"}


def describe(desc: str) -> tuple[str, str]:
    """(key, kind) for a bank description. kind: merchant | payee | transfer | income."""
    d = re.sub(r"\s+", " ", desc).strip()
    low = d.lower()
    if any(w in low for w in ("linked account", "internal transfer", "home loan", "loan repayment", "to loan", "offset",
                              "direct debit to account", "vanguard")):
        return "TRANSFER", "transfer"      # own accounts: loan repayments, Personal Investor auto-invest
    if re.fullmatch(r"(transfer )?(to|from) account xx\d{3,4}", low):
        return "TRANSFER", "transfer"      # bare account number, no name: Macquarie's own-account transfers (the mortgage repayment)
    if low.startswith("interest"):
        return "INTEREST", "income"
    if re.match(r"^(atm )?withdrawal", low):
        return "CASH WITHDRAWAL", "merchant"
    if m := re.match(r"^(?:recurring )+payment to (.+?)(?: - .*)?$", d, re.I):   # direct debits to billers
        words = [w for w in re.sub(r"[^A-Z&.' -]", " ", m.group(1).upper()).split() if w not in STATES]
        return " ".join(words[:3])[:40] or "UNKNOWN", "merchant"
    m = re.match(r"^(?:recurring )?(?:funds )?(?:transfer )?(to|from) (.+?)(?: - .*)?$", d, re.I)
    if m and not low.startswith(("purchase", "online purchase")):
        name = re.sub(r"[^A-Z ]", "", m.group(2).upper()).strip()
        name = re.sub(r"\s+", " ", name)[:40] or "UNKNOWN"
        return f"{m.group(1).upper()} {name}", "payee"
    body = re.sub(r"^(online purchase from|purchase (at|from)|debit card purchase|refund from|bpay( to)?|direct debit( to)?|eftpos)\s+", "", d, flags=re.I)
    body = re.sub(r"^(SQ|ZLR|PP|SP|LS|IZ|CKO|PAYPAL) ?\*", "", body.upper())
    words = [w for w in re.sub(r"[^A-Z&.' -]", " ", body).split() if w not in STATES]
    key = " ".join(words[:3]) or "UNKNOWN"
    return key[:40], "merchant"


def rule_id(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def builtin(key: str) -> str | None:
    return next((cat for rx, cat in _BUILTIN if rx.search(key)), None)


def learned(key: str, rules: dict[str, tuple[str, str]]) -> str | None:
    """Your own choices for other branches of the same merchant. rules: key -> (category, source).

    Same first two words as a merchant you've sorted, or the same first word as at least two of them. Every rule that
    shares those words has to agree, so a first word like a suburb or "THE" teaches nothing.
    """
    words = key.split()
    for n, need in ((2, 1), (1, 2)):
        if len(words) < n or len("".join(words[:n])) < 4:
            continue
        same = [v for k, v in rules.items() if k != key and not k.startswith(("TO ", "FROM ")) and k.split()[:n] == words[:n]]
        mine = [cat for cat, source in same if source == "user"]
        if len(mine) >= need and len({cat for cat, _ in same}) == 1:
            return mine[0]
    return None


def shop_names() -> dict[str, str]:
    """Merchant key -> the tidy shop name the bank feed gives some payments ("BWS", "7-ELEVEN"), upper case."""
    out = {}
    for p in config.RAW.glob("rb-*.json"):
        for t in json.loads(p.read_text())["transactions"].values():
            if t.get("merchant_name"):
                out[describe(t.get("description") or "")[0]] = t["merchant_name"].upper()
    return out


def learned_shop(key: str, rules: dict[str, tuple[str, str]], names: dict[str, str]) -> str | None:
    """Like learned(), for keys the feed gives the same shop name (two spellings of one chain)."""
    name = names.get(key)
    same = [v for k, v in rules.items() if k != key and name and names.get(k) == name]
    return same[0][0] if any(src == "user" for _, src in same) and len({cat for cat, _ in same}) == 1 else None


def fingerprint(con) -> str:
    """Changes when any rule changes, in the table or in the built-in list, so the page is republished."""
    rows = [tuple(r) for r in con.execute("SELECT key, category, confirmed FROM rules ORDER BY key")]
    return hashlib.sha256(json.dumps([rows, BUILTIN]).encode()).hexdigest()


def load_rules(con) -> dict[str, str]:
    return {r["key"]: r["category"] for r in con.execute("SELECT key, category FROM rules")}


def category(desc: str, amount: float, rules: dict[str, str]) -> str:
    key, kind = describe(desc)
    if kind == "transfer":
        return config.TRANSFER
    if kind == "income":
        return config.INCOME
    cat = rules.get(key) or (builtin(key) if kind == "merchant" else None)
    if amount > 0 and kind == "merchant":
        # money back from a merchant is a refund in that merchant's category; otherwise income
        return cat if desc.lower().startswith("refund") and cat in SPEND else config.INCOME
    if cat:
        return cat
    if kind == "payee":
        return config.INCOME if amount > 0 else "Other"
    return "Other"


def refresh(con) -> int:
    """Make sure every merchant/payee in the bank data has a rule. Returns how many new suggestions were made."""
    counts: dict[str, list] = {}
    for t in con.execute("SELECT t.desc, t.amount FROM txns t JOIN accounts a ON a.key=t.account WHERE a.kind='bank'"):
        key, kind = describe(t["desc"])
        if kind in ("merchant", "payee") and not (kind == "merchant" and t["amount"] > 0 and not t["desc"].lower().startswith("refund")):
            c = counts.setdefault(key, [kind, 0, t["amount"]])
            c[1] += 1
    existing = {r["key"]: (r["category"], r["source"]) for r in con.execute("SELECT key, category, source FROM rules")}
    names = shop_names()
    new_merchants = []
    for key, (kind, n, amount) in counts.items():
        con.execute("UPDATE rules SET seen=? WHERE key=?", (n, key))
        if key in existing and existing[key][1] == "user":
            continue            # your choice always wins
        # then what you chose for other branches, then the built-in list (both also correct older automatic guesses)
        cat, source = (learned(key, existing) or learned_shop(key, existing, names), "learned") if kind == "merchant" else (None, "")
        if not cat and kind == "merchant":
            cat, source = builtin(key) or builtin(names.get(key, "")), "builtin"
        if key in existing:
            if cat and (cat, source) != existing[key]:
                con.execute("UPDATE rules SET category=?, source=?, confirmed=1 WHERE key=?", (cat, source, key))
            continue
        if cat:
            con.execute("INSERT INTO rules VALUES (?,?,?,?,?,?)", (key, rule_id(key), cat, source, 1, n))
        elif kind == "payee":
            con.execute("INSERT INTO rules VALUES (?,?,?,?,?,?)", (key, rule_id(key), config.INCOME if key.startswith("FROM ") else "Other", "auto", 0, n))
        else:
            new_merchants.append(key)
    suggestions = ask_claude(new_merchants) if new_merchants else {}
    for key in new_merchants:
        con.execute("INSERT INTO rules VALUES (?,?,?,?,?,?)", (key, rule_id(key), suggestions.get(key, "Other"),
                                                              "claude" if key in suggestions else "auto", 0, counts[key][1]))
    con.commit()
    return len(new_merchants)


def apply_confirmed(con, items: list[dict]) -> list[str]:
    """Confirmed categories from the page. Returns the ids applied (to acknowledge to the worker)."""
    done = []
    for it in items:
        cat = it.get("category")
        if cat not in config.ALL_CATEGORIES:
            done.append(it.get("id"))
            continue
        cur = con.execute("UPDATE rules SET category=?, source='user', confirmed=1 WHERE id=?", (cat, it.get("id")))
        if cur.rowcount == 0 and it.get("merchant"):
            key = str(it["merchant"])[:40]
            con.execute("INSERT INTO rules VALUES (?,?,?,?,?,0) ON CONFLICT(key) DO UPDATE SET category=excluded.category, source='user', confirmed=1",
                        (key, rule_id(key), cat, "user", 1))
        done.append(it.get("id"))
    con.commit()
    return done


SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {
    "merchant": {"type": "string"}, "category": {"type": "string", "enum": SPEND}}, "required": ["merchant", "category"]}}},
    "required": ["items"]}


def ask_claude(keys: list[str]) -> dict[str, str]:
    """Suggest a category per merchant name. Sends merchant names only."""
    if os.environ.get("FIN_NO_CLAUDE") or not keys:
        return {}
    claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    out: dict[str, str] = {}
    for i in range(0, len(keys), 80):
        batch = keys[i:i + 80]
        prompt = ("Australian card-statement merchant names (shortened, location removed). For each, pick the most likely "
                  f"spending category from: {', '.join(SPEND)}. In Australia a 'hotel' is usually a pub: pubs, bottle shops, servos "
                  "and takeaway are Dining out. Children's activities and play centres are Family. Florists are Gifts & donations. "
                  "Use Other if unsure.\n\n" + "\n".join(batch))
        cmd = [claude, "-p", "--output-format", "json", "--model", config.MODEL, "--tools", "", "--json-schema", json.dumps(SCHEMA),
               "--no-session-persistence", "--strict-mcp-config"]
        try:
            with tempfile.TemporaryDirectory() as cwd:
                r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=cwd, timeout=300)
            d = json.loads(r.stdout)
            items = (d.get("structured_output") or {}).get("items") or json.loads(d.get("result") or "{}").get("items", [])
        except Exception as e:  # noqa: BLE001
            print(f"claude suggestions skipped ({type(e).__name__})")
            continue
        wanted = set(batch)
        for it in items:
            if it.get("merchant") in wanted and it.get("category") in SPEND:
                out[it["merchant"]] = it["category"]
    return out
