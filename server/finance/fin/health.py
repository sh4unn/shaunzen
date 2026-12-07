"""Is the Redbark (Macquarie) feed still bringing in data?

Two checks, both from data already on this server:
  - fetch: the last successful Redbark fetch is more than STALE_FETCH_H hours old (fetches run every 6 hours);
  - data:  the newest posted transaction across the Redbark accounts is more than STALE_TXN_DAYS days old
           (a lapsed consent can still answer 200 with nothing new).

The result goes into the summary as "feed" (dates only, no figures), so finance.html and the launcher's
Finance dot can show it. The "bank feed stalled" email is separate (sync.emails, 30 h without a fetch).
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from . import config, model, redbark

STALE_FETCH_H = 24
STALE_TXN_DAYS = 5


def _newest_txn() -> str | None:
    newest = None
    for p in config.RAW.glob("rb-*.json"):
        try:
            dates = [t.get("date") for t in json.loads(p.read_text()).get("transactions", {}).values()]
        except (OSError, ValueError):
            continue
        d = max((x for x in dates if x), default=None)
        if d and (newest is None or d > newest):
            newest = d
    return newest[:10] if newest else None


def feed(con) -> dict:
    """{"status": "ok"|"stale"|"off", "fetched": YYYY-MM-DD|None, "newest": YYYY-MM-DD|None, "error": str|None}.

    Day-level dates only, so the summary (and its hash) changes at most once a day while all is well.
    """
    if not redbark.enabled():
        return {"status": "off", "fetched": None, "newest": None, "error": None}
    ok_at = model.kv_get(con, "redbark_at")
    newest = _newest_txn()
    stale = (not ok_at or time.time() - ok_at > STALE_FETCH_H * 3600
             or not newest or (datetime.now(ZoneInfo(config.TZ)).date() - date.fromisoformat(newest)).days > STALE_TXN_DAYS)
    return {"status": "stale" if stale else "ok",
            "fetched": datetime.fromtimestamp(ok_at, ZoneInfo(config.TZ)).date().isoformat() if ok_at else None,
            "newest": newest,
            "error": model.kv_get(con, "redbark_error")}
