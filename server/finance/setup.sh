#!/bin/bash
# Install or update finance-sync on the home server (homelab). Run with sudo. Safe to re-run.
#   bash setup.sh [branch]
# Needs: ~shaun/finance/.secrets/finance_secret (the worker's FINANCE_SECRET), Python 3 with venv (installed if
# missing), gh logged in as shaun. Creates the upload key on first run and publishes its public key.
set -euo pipefail
BRANCH="${1:-main}"
command -v python3 >/dev/null && python3 -m venv --help >/dev/null || apt-get install -y -q python3-venv >/dev/null

sudo -iu shaun bash -s "$BRANCH" <<'USER'
set -euo pipefail
BRANCH="$1"
umask 077
install -d -m 700 ~/finance ~/finance/.secrets ~/finance/data ~/finance/data/raw
test -s ~/finance/.secrets/finance_secret || { echo "missing ~/finance/.secrets/finance_secret"; exit 1; }
chmod 600 ~/finance/.secrets/finance_secret
cd ~/finance
if [ ! -d app/.git ]; then
  gh repo clone sh4unn/shaunzen app -- -q --filter=blob:none --sparse
  git -C app sparse-checkout set server/finance
fi
git -C app fetch -q origin "$BRANCH"
git -C app checkout -q "$BRANCH"
git -C app pull -q --ff-only origin "$BRANCH"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r app/server/finance/requirements.txt
cd app/server/finance
../../../.venv/bin/python -m fin.sync --setup
echo "OK: branch $(git -C ~/finance/app branch --show-current) @ $(git -C ~/finance/app rev-parse --short HEAD)"
USER

install -m 644 /home/shaun/finance/app/server/finance/systemd/finance-sync.service /home/shaun/finance/app/server/finance/systemd/finance-sync.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now finance-sync.timer
systemctl list-timers finance-sync.timer --no-pager
