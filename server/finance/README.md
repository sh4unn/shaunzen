# finance-sync

Server side of `finance.html`. It turns exports you download yourself into the monthly summary the page shows. Tracking and reporting only, not advice.

No bank or Vanguard logins are used, stored or automated. This folder is code only. All financial data stays on the home server (`homelab`) under `~/finance` of the server user (mode 700). `setup.sh` and the systemd unit use the homelab layout (`/home/shaun`); a failed run alerts Shaun via ntfy and Telegram:

| Path | What |
|---|---|
| `.secrets/finance_secret` | The worker's `FINANCE_SECRET` (bearer for `/agent/finance/*`) |
| `.secrets/upload_key.pem` | RSA-3072 private key. The page encrypts uploads to its public key, so Cloudflare only holds ciphertext |
| `data/raw/` | Decrypted exports (mode 600). Everything is rebuilt from these |
| `data/finance.db` | SQLite: transactions, balances, category rules, budgets, email state |

## Flow

1. You upload exports on `finance.html`. The browser encrypts them, and the worker keeps the ciphertext for up to 14 days.
2. Every 15 minutes, `finance-sync.timer` runs `python -m fin.sync` under flock. It reads `/agent/finance/inbox`, decrypts new files, rebuilds from all raw files, refreshes category suggestions and `PUT`s the summary.
3. The summary holds monthly totals only: balances, contributions, growth inputs and spending by category. No transactions or account numbers.
   The exceptions are merchant-level lists: top discretionary merchants, and automatic payments (`fin/recurring.py`: each recurring debit's name, amount, cadence and last/next date, so the page can show what you're committed to).
4. Emails go through `gh workflow run email-me.yml -R sh4unn/book-register` with fixed wording and no figures:
   - summary updated;
   - a budget was exceeded;
   - balances due, sent on the 7th if nothing has arrived that month;
   - bank feed stalled, if Redbark hasn't fetched for 30 hours (at most weekly, re-armed after the next good fetch).

## What to download (monthly)

| Account | Export | Parsed as |
|---|---|---|
| Macquarie | Nothing: it comes through Redbark (below). The **Transaction Listing Report** PDF still parses, as a fallback or for history before Redbark | Transactions and running balance. Same-day lines may come out of order or with the date after the description; the parser handles both |
| Vanguard Personal Investor | **Account Performance Report** PDF for last month | Opening, net deposits and withdrawals, closing |
| Vanguard Super | **account activity** CSV (`Date, Description, Type, Amount`) | Contributions, fees, insurance, roll-ins. It has no balance |
| Vanguard Super | A statement PDF with the balance (layout not seen yet) | Opening and closing balance |

## Macquarie via Redbark

When `~/finance/.secrets/redbark_token` exists (a Redbark API key, mode 600), `fin/redbark.py` pulls posted Macquarie transactions and balances from Redbark's v2 API every 6 hours. That replaces the Transaction Listing PDFs. A failed fetch is logged as `redbark skipped: …` and retried on the next run (every 15 minutes); after 30 hours without a good fetch you get the "bank feed stalled" email. Each account is kept as `data/raw/rb-<hash>.json`.

- From an account's first Redbark transaction onwards, Redbark is treated as correct and overlapping PDF rows are dropped.
- Accounts are matched by the last 4 digits of the account number.
- Earlier daily balances are worked back from the current balance.
- Run `python -m fin.sync --redbark` to fetch now.
- The consent is read-only and lapses after at most 12 months, so renew it in Redbark.
- Feed health (`fin/health.py`) is published in the summary as `feed`: `stale` if the last good fetch is over 24 hours old or the newest posted transaction is over 5 days old (a lapsed consent can still answer with nothing new). It shows as the **Bank feed** pill on `finance.html` and the **Finance** dot on the launcher, which also goes red if no good fetch has been reported for 2 days (finance-sync itself stopped). Dates only, no figures.
- To check it's live: `journalctl -u finance-sync --since -7h | grep redbark` should show `redbark: N accounts, …` within the last 6 hours, and no `redbark skipped`.

## Personal Investor deposits from the bank

Vanguard direct debits on the Macquarie accounts count as money into Personal Investor, but only for dates that no Account Performance Report or Vanguard CSV already covers, so nothing is counted twice. With those and a typed month-end balance, contributions vs growth needs no Vanguard export at all.

## Categories

- Your own choice for a merchant always wins. A new branch of a merchant you have sorted gets the same category (`learned` in `fin/categorise.py`), then the built-in rules there apply. Where the bank feed gives a tidy shop name, branches are matched by that too. Changing a built-in rule also re-sorts past payments it covers, except ones you chose.
- Any other merchant gets a suggestion from `claude -p` (Haiku). Claude sees **merchant names only**: no amounts, dates, people's names or account numbers.
- Payments to and from people are never sent to Claude. You choose their category on the page or in the weekly Telegram question, which never shows Claude the person's name.
- Transfers between your own accounts and loan repayments are not counted as spending.

## Install or update (on homelab, with sudo)

```bash
sudo bash /home/shaun/finance/app/server/finance/setup.sh main   # after the first clone
```

On the first install, fetch `setup.sh` from the repo, or clone the repo as shaun first.

## Useful commands (as shaun, in `~/finance/app/server/finance`)

```bash
../../../.venv/bin/python -m fin.sync --rebuild   # re-read every raw file after a parser change
../../../.venv/bin/python -m fin.sync --dry-run   # no network or email; prints the summary's shape, no figures
journalctl -u finance-sync -n 50                  # counts only
```
