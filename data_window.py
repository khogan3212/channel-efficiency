#!/usr/bin/env python3
"""ONE data window for every source.
  window start = the day after the frozen history ends (data_lock.json: locked_through)
  cutoff       = data_cutoff.json, written once per refresh (default = yesterday)
Every step of a refresh reads these two dates, so spend, leads, opportunities and revenue all stop on the same day.

  python3 data_window.py set 2025-05-18     write the shared cutoff
  python3 data_window.py show
  python3 data_window.py reset              forget the freeze and every lock (run_demo.sh starts with this)"""
import os
import sys
from datetime import date, timedelta

import config
import paths


def _lock_file():
    return os.path.join(paths.HOME, "data_lock.json")


def _cutoff_file():
    return os.path.join(paths.HOME, "data_cutoff.json")


def today():
    """CHANNEL_EFF_TODAY pins the clock so the demo and the tests give the same output on any day."""
    v = os.environ.get("CHANNEL_EFF_TODAY")
    return date.fromisoformat(v) if v else date.today()


def lock_state():
    return paths.jload(_lock_file(), {"locked_through": None, "locked_quarters": []})


def write_lock_state(state):
    paths.jdump(state, _lock_file(), indent=1)


def hist_start():
    return date.fromisoformat(config.HISTORY_START)


def locked_through():
    """last day of the frozen history, or None when nothing has been frozen yet"""
    v = lock_state().get("locked_through")
    return date.fromisoformat(v) if v else None


def window_start():
    """first day the forward pipeline covers"""
    lt = locked_through()
    return lt + timedelta(days=1) if lt else hist_start()


def locked_quarters():
    """quarters locked at close: spend and lead facts are snapshots in locked/, outcomes keep accruing"""
    return list(lock_state().get("locked_quarters", []))


def q_bounds(q):
    n, y = int(q[1]), int(q.split()[1])
    lo = date(y, 3 * n - 2, 1)
    hi = date(y + (n == 4), (3 * n) % 12 + 1, 1) - timedelta(days=1)
    return lo, hi


def is_closed(q):
    """frozen with the history, or locked since"""
    lt = locked_through()
    return q in locked_quarters() or bool(lt and q_bounds(q)[1] <= lt)


def q_sort(q):
    return int(q.split()[1]), int(q[1])


def cutoff():
    c = paths.jload(_cutoff_file(), {})
    return date.fromisoformat(c["cutoff"]) if c else today() - timedelta(days=1)


def write_cutoff(d):
    if d >= today():
        raise SystemExit("cutoff %s is not a complete day yet (today is %s)" % (d, today()))
    if d < window_start():
        raise SystemExit("cutoff %s is before the live window starts (%s)" % (d, window_start()))
    paths.jdump({"cutoff": d.isoformat(), "window_start": window_start().isoformat()}, _cutoff_file(), indent=1)


def qlabel(d):
    return "Q%d %d" % ((d.month - 1) // 3 + 1, d.year)


def mlabel(d):
    return "%04d-%02d" % (d.year, d.month)


def q_of_month(m):
    return "Q%d %s" % ((int(m[5:7]) - 1) // 3 + 1, m[:4])


def quarters(lo, hi):
    out = []
    for m in months(lo, hi):
        q = q_of_month(m)
        if q not in out:
            out.append(q)
    return out


def months(lo, hi):
    out = []
    y, m = lo.year, lo.month
    while (y, m) <= (hi.year, hi.month):
        out.append("%04d-%02d" % (y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def last_complete_month_end(d):
    """d itself when d is a month end, otherwise the end of the month before"""
    return d if (d + timedelta(days=1)).day == 1 else d.replace(day=1) - timedelta(days=1)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "set":
        write_cutoff(date.fromisoformat(sys.argv[2]))
    elif sys.argv[1:] == ["reset"]:
        write_lock_state({"locked_through": None, "locked_quarters": []})
    elif sys.argv[1:] != ["show"]:
        sys.exit(__doc__)
    print("window %s to %s | frozen through %s | locked %s" % (
        window_start(), cutoff(), locked_through(), ", ".join(locked_quarters()) or "none"))
