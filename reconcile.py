#!/usr/bin/env python3
"""Whole-dashboard reconciliation. Reads the data back OUT OF THE BUILT PAGE and checks that the raw rows a viewer can
export reproduce every aggregate the page shows and every intermediate file the build wrote: all segments, channels and
quarters found in the data, not a fixed list. Exits 1 and prints every mismatch if anything is off.

  python3 reconcile.py [page.html]"""
import json
import re
import sys
from collections import defaultdict

import config
import data_window as W
import paths


def page_data(path):
    """{name: value} of every data block in a built page"""
    with open(path, encoding="utf-8") as f:
        found = re.findall(r"^  var (\w+) = (.*);  // @data$", f.read(), re.M)
    return {name: json.loads(js) for name, js in found}


def total(rows, keys, val):
    out = defaultdict(float)
    for r in rows:
        out[tuple(r[k] for k in keys)] += val(r)
    return out


def flat(nested, depth):
    """{a: {b: {c: v}}} -> {(a, b, c): v}"""
    if depth == 0:
        return {(): nested}
    return {(k,) + rest: v for k, sub in nested.items() for rest, v in flat(sub, depth - 1).items()}


class Checker:
    def __init__(self):
        self.count, self.bad = 0, []

    def same(self, label, a, b, tol=0.0):
        for k in sorted(set(a) | set(b)):
            self.count += 1
            x, y = a.get(k, 0), b.get(k, 0)
            if abs(x - y) > tol + 1e-6:
                self.bad.append("%s %s: %s vs %s" % (label, " / ".join(map(str, k)), round(x, 2), round(y, 2)))


def won(r):
    return "won" in r["st"].lower()


def check(d, build=paths.jload):
    c = Checker()
    b = lambda name: build(paths.build(name + ".json"))
    cells = {(s, ch, q): cell for s, qs in d["REAL_DATA"].items() for q, chs in qs.items() for ch, cell in chs.items()}
    real = lambda f: {k: v[f] for k, v in cells.items()}
    spend, leads, opps, revs = d["SPEND_DETAIL"], d["LEAD_DETAIL"], d["OPP_DETAIL"], d["REV_DETAIL"]
    CELL = ("seg", "ch", "q")

    known = {(s, ch, q) for s in config.segment_keys() for ch in config.CHANNELS for q in d["QUARTERS"]}
    c.same("unknown segment, channel or quarter", {k: 1 for r in spend + leads + opps + revs
                                                   for k in [tuple(r[x] for x in CELL)] if k not in known}, {})
    # leads
    n = lambda r: r["leads"]
    c.same("leads: rows vs summary", total(leads, CELL, n), real("leads"))
    c.same("leads: rows vs conversion points", total(leads, ("seg", "ch", "cp"), n), total(b("convpoint"), ("seg", "ch", "cp"), n))
    c.same("leads: rows vs ad formats", total(leads, ("seg", "ch", "fmt"), n), flat(b("format_data"), 3))
    # opportunities, in total and per credit tier
    for sfx, tier in (("", None), ("_p", "primary"), ("_i", "influenced")):
        rows = [r for r in opps if tier in (None, r["match"])]
        for f, val in (("opps", lambda r: 1), ("wins", won), ("pipeline", lambda r: r["amt"])):
            c.same("%s%s: rows vs summary" % (f, sfx), total(rows, CELL, val), real(f + sfx))
            c.same("%s%s: rows vs conversion points" % (f, sfx), total(rows, ("seg", "ch", "cp"), val),
                   total(b("convpoint"), ("seg", "ch", "cp"), lambda r: r[f + sfx]))
    # spend
    v = lambda r: r["spend"]
    cent = 0.005
    c.same("spend: rows vs summary", total(spend, CELL, v), real("spend"), cent)
    c.same("spend: rows vs conversion points", total(spend, ("seg", "ch", "cp"), v), flat(b("conv_spend"), 3), cent)
    c.same("spend: rows vs ad formats", total(spend, ("seg", "ch", "fmt"), v), flat(b("format_spend"), 3), cent)
    months = [{"seg": s, "ch": ch, "m": m, "q": W.q_of_month(m), "spend": x} for (s, ch, m), x in flat(d["SPEND_MONTHLY_CH"], 3).items()]
    c.same("spend: months vs summary", total(months, CELL, v), real("spend"), cent)
    c.same("spend: channel months vs segment months", total(months, ("seg", "m"), v), flat(d["SPEND_MONTHLY"], 2), cent)
    # revenue and customers
    booked = [dict(seg=r["seg"], ch=r["ch"], cp=r["cp"], match=r["match"], m=m, q=W.q_of_month(m), v=x) for r in revs for m, x in r["rm"].items()]
    val = lambda r: r["v"]
    fin, conv = b("finance"), b("conv_finance")
    for i, (sfx, tier) in enumerate((("", None), ("_p", "primary"), ("_i", "influenced"))):
        rows = [r for r in booked if tier in (None, r["match"])]
        cust = [r for r in revs if tier in (None, r["match"])]
        c.same("revenue%s: rows vs summary" % sfx, total(rows, CELL, val), real("revenue" + sfx))
        c.same("revenue%s: rows vs finance" % sfx, total(rows, CELL, val),
               {(s, ch, q): x[i] for s, chs in fin.items() for ch, p in chs.items() for q, x in p["R"].items()})
        c.same("revenue%s: rows vs months" % sfx, total(rows, ("seg", "m"), val), {k: x["realized" + sfx] for k, x in flat(d["TREND_REV"], 2).items()})
        c.same("revenue%s: rows vs conversion points" % sfx, total(rows, ("seg", "ch", "cp"), val), {k: x[i] for k, x in flat(conv, 3).items()})
        c.same("customers%s: rows vs summary" % sfx, total(cust, CELL, lambda r: 1), {k: x["active" + sfx] + x["churned" + sfx] for k, x in flat(d["FIN"], 3).items()})
        c.same("run-rate%s: rows vs finance" % sfx, total(cust, CELL, lambda r: r["runrate"]),
               {(s, ch, q): x["runrate" + sfx] for s, chs in fin.items() for ch, p in chs.items() for q, x in p["C"].items()})
    c.same("realized: rows vs their own months", {(r["n"],): r["realized"] for r in revs}, {(r["n"],): sum(r["rm"].values()) for r in revs})
    c.same("self-serve: customer table vs revenue rows", total(d["SELF_DETAIL"], CELL, lambda r: r["rev"]),
           total([r for r in revs if r["seg"] == config.SELF_SERVE], CELL, lambda r: r["realized"]))
    return c


def main():
    d = page_data(sys.argv[1] if len(sys.argv) > 1 else paths.DASHBOARD)
    if d["CUTOFF"] != W.cutoff().isoformat():
        sys.exit("the page was built for %s, the current cutoff is %s: run ./build_forward.sh" % (d["CUTOFF"], W.cutoff()))
    c = check(d)
    for line in c.bad:
        print("  MISMATCH " + line)
    print("  reconcile: %d checks, %d mismatches%s" % (c.count, len(c.bad), "" if c.bad else ". ALL CHECKS PASS"))
    sys.exit(1 if c.bad else 0)


if __name__ == "__main__":
    main()
