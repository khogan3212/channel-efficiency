#!/usr/bin/env python3
"""Lock a closed quarter.
  python3 lock_quarter.py "Q1 2025"
Snapshots, from the CURRENT build so that locking changes no numbers:
  locked/spend_<Q>.json    every spend row of the quarter
  locked/members_<Q>.json  every paid campaign member whose lead date falls in the quarter, with its resolved channel,
                           segment, conversion point and format
then adds the quarter to data_lock.json. From the next refresh on, the quarter's spend is never pulled again and its
leads never change. Opportunity outcomes and revenue keep accruing.
Run it right after a normal build, then rebuild: the rebuild must give the same numbers (weekly_check.py proves it)."""
import os
import sys
from datetime import date, timedelta

import config
import data_window as W
import member_lock
import paths


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    q = sys.argv[1]
    lo, hi = W.q_bounds(q)
    opens = hi + timedelta(days=config.LOCK_DELAY_DAYS)
    if W.is_closed(q):
        sys.exit("%s is already locked" % q)
    if W.today() < opens:
        sys.exit("%s ends %s: it can be locked from %s" % (q, hi, opens))
    if W.cutoff() < hi:
        sys.exit("the current build stops at %s, before %s ends: run ./build_forward.sh first" % (W.cutoff(), q))
    if paths.jload(paths.build("built_for.json"), {}).get("cutoff") != W.cutoff().isoformat():
        sys.exit("the files in build/ were made for another cutoff: run ./build_forward.sh first")
    before = [x for x in W.quarters(W.window_start(), lo) if x != q and x not in W.locked_quarters()]
    if before:
        sys.exit("lock %s first" % before[0])

    rows = [r for r in paths.jload(paths.build("spend_raw_new.json")) if r["q"] == q]
    touches = [dict(t, date=date.fromisoformat(t["date"])) for t in paths.jload(paths.build("touches_new.json"))]
    paths.jdump({"quarter": q, "locked_on": W.today().isoformat(), "source_cutoff": W.cutoff().isoformat(), "rows": rows},
                os.path.join(paths.LOCKED, "spend_%s.json" % q.replace(" ", "_")))
    n = member_lock.save(q, touches, W.today())
    state = W.lock_state()
    state["locked_quarters"] = sorted(set(state["locked_quarters"]) | {q}, key=W.q_sort)
    W.write_lock_state(state)
    print("  locked %s: $%s spend, %d campaign members" % (q, format(round(sum(r["spend"] for r in rows)), ","), n))


if __name__ == "__main__":
    main()
