#!/bin/bash
# Refresh the dashboard with ONE command.
#   ./build_forward.sh               cutoff = yesterday
#   ./build_forward.sh 2025-05-18    explicit cutoff
# Every source stops on the same cutoff (data_cutoff.json) and starts the day after the frozen history (data_lock.json).
# The new page is built as build/next.html and only replaces the live page when every check passes.
set -euo pipefail
cd "$(dirname "$0")"
HOME_DIR="${CHANNEL_EFF_HOME:-$PWD}"
PAGE="$HOME_DIR/channel-efficiency-dashboard.html"
[ -f "$HOME_DIR/data_lock.json" ] || { echo "Freeze the history first: python3 freeze_history.py <last day> --as-of <date>"; exit 1; }
CUTOFF="${1:-$(python3 -c 'import data_window as W, datetime; print(W.today() - datetime.timedelta(days=1))')}"
trap '[ $? -eq 0 ] || echo "FAILED: the live page was not changed"' EXIT

python3 data_window.py set "$CUTOFF"
echo "[1/6] spend";                               python3 load_spend.py
echo "[2/6] leads and opportunities";             python3 cm_etl_forward.py
echo "[3/6] spend by segment, from the leads";    python3 cm_convspend.py
echo "[4/6] revenue";                             python3 cm_finance_forward.py
echo "[5/6] merge the frozen past, then split spend by conversion point and month"
python3 merge_dashboard_data.py
python3 apply_method_c.py
python3 build_monthly_spend.py
echo "[6/6] page and checks"
python3 build_dashboard.py "$HOME_DIR/build/next.html"
python3 reconcile.py "$HOME_DIR/build/next.html"
if [ -f "$PAGE" ]; then python3 weekly_check.py "$PAGE" "$HOME_DIR/build/next.html"; fi
mv "$HOME_DIR/build/next.html" "$PAGE"
echo "  published $(basename "$PAGE")"
