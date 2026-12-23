#!/usr/bin/env python3
"""Ad spend for the live window -> build/spend_raw_new.json, one row per channel x campaign x month x landing offer x format.
A credit or refund is a negative row and lowers its campaign's month, which can end up below zero.
Locked quarters come from locked/spend_<Q>.json and are never pulled again, so a platform restating last quarter's
spend cannot move a closed number."""
from collections import defaultdict
import os

import config
import data_window as W
import paths
import sources


def norm_offer(o):
    return o if o in config.CONVERSION_POINTS else "Other"


def rows_for(lo, hi):
    cents = defaultdict(int)
    for r in sources.ad_spend(lo, hi):
        ch = config.PLATFORMS.get(r["platform"])
        if ch is None:
            raise SystemExit("ad platform %r has no channel in config.PLATFORMS" % r["platform"])
        fmt = (r["ad_format"] or "").strip() or "Unknown"
        cents[(ch, r["campaign"].strip(), r["date"][:7], norm_offer(r["landing_offer"]), fmt)] += round(float(r["spend"]) * 100)
    return [{"ch": k[0], "camp": k[1], "month": k[2], "q": W.q_of_month(k[2]), "cp": k[3], "fmt": k[4], "spend": v / 100}
            for k, v in sorted(cents.items()) if v]


def main():
    locked = W.locked_quarters()
    rows = []
    for q in locked:
        rows += paths.jload(os.path.join(paths.LOCKED, "spend_%s.json" % q.replace(" ", "_")))["rows"]
    live = [r for r in rows_for(W.window_start(), W.cutoff()) if r["q"] not in locked]
    rows += live
    paths.jdump(rows, paths.build("spend_raw_new.json"))
    print("  spend rows: %d live, %d from locked quarters, total $%s" % (
        len(live), len(rows) - len(live), format(round(sum(r["spend"] for r in rows)), ",")))


if __name__ == "__main__":
    main()
