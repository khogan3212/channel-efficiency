#!/usr/bin/env python3
"""Monthly spend for the trend charts, by segment x channel, plus the funnel-stage share of each month.
The page multiplies monthly spend by these shares when a stage is picked. A campaign's month is spread over conversion
points like its quarter (method C), so a stage's months add up to the same stage in the quarterly tables. The part of a
month no stage claims stays unassigned. Runs after apply_method_c.py."""
from collections import defaultdict

import config
import data_window as W
import paths
from cm_convspend import nest
from funnel_stage import stage_of


def shares(month_rows, detail, keys):
    mix = defaultdict(lambda: defaultdict(float))            # campaign x quarter -> {stage or None: dollars}
    for r in detail:
        mix[r["seg"], r["ch"], r["camp"], r["q"]][stage_of(r["camp"], r["cp"])] += r["spend"]
    cost, spent = defaultdict(lambda: defaultdict(float)), defaultdict(float)
    for r in month_rows:
        m = mix[r["seg"], r["ch"], r["camp"], W.q_of_month(r["month"])]
        if min(m.values(), default=0) < 0 < max(m.values(), default=0):
            m = {st: abs(v) for st, v in m.items()}          # credits on one stage only: a net total is no divisor
        whole, key = sum(m.values()), tuple(r[k] for k in keys)
        spent[key] += r["spend"]
        for st, v in m.items():
            cost[key][st] += r["spend"] * v / whole if whole else 0
    out = {}
    for k in sorted(spent):
        total, d = round(spent[k], 2), out
        for part in k[:-1]:
            d = d.setdefault(part, {})
        d[k[-1]] = {s: round(cost[k][s] / total, 8) if total else 0 for s in config.STAGES}
    return out


def main():
    rows, quarterly = paths.jload(paths.build("spend_month_detail.json")), paths.jload(paths.build("spend.json"))
    detail = paths.jload(paths.build("spend_detail.json"))
    by_q = nest([dict(r, q=W.q_of_month(r["month"])) for r in rows], ("seg", "ch", "q"))
    if by_q != quarterly:
        raise SystemExit("monthly spend does not add up to spend.json: re-run cm_convspend.py and the merge")
    paths.jdump(nest(rows, ("seg", "ch", "month")), paths.build("spend_monthly_ch.json"))
    paths.jdump(shares(rows, detail, ("seg", "ch", "month")), paths.build("spend_stage_mo_ch.json"))
    print("  monthly spend: %d months, ties to the quarters" % len({r["month"] for r in rows}))


if __name__ == "__main__":
    main()
