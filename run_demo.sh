#!/bin/bash
# The whole life of the pipeline on invented data, with the clock pinned so every run gives the same files:
# sample data -> freeze 2024 -> build through 10 April -> lock Q1 -> build through 18 May -> check that Q1 did not move.
# Everything it writes goes to demo/ (or CHANNEL_EFF_HOME), so it never touches a real build in this folder.
set -euo pipefail
cd "$(dirname "$0")"
export CHANNEL_EFF_HOME="${CHANNEL_EFF_HOME:-$PWD/demo}"
export CHANNEL_EFF_SOURCE="$PWD/sample_data"

echo "== sample data";                      python3 make_sample_data.py
export CHANNEL_EFF_TODAY=2025-04-11
python3 data_window.py reset >/dev/null
echo "== freeze the history through 2024";  python3 freeze_history.py 2024-12-31 --as-of 2025-03-31
echo "== build through 2025-04-10";         ./build_forward.sh 2025-04-10
echo "== lock Q1 2025";                     python3 lock_quarter.py "Q1 2025"
export CHANNEL_EFF_TODAY=2025-05-19
echo "== build through 2025-05-18";         ./build_forward.sh 2025-05-18
echo
echo "Open $CHANNEL_EFF_HOME/channel-efficiency-dashboard.html"
