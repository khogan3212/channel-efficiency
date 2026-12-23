#!/usr/bin/env python3
"""Check a refresh against the page it replaces.
  python3 weekly_check.py previous_page.html [current_page.html]
Exits 1 if the spend or the leads of any frozen or locked quarter changed in any segment x channel, which must never
happen. Prints the totals before and after and how much the open quarters moved."""
import sys

import data_window as W
import paths
from reconcile import page_data


def changed(before, after, quarters):
    """every closed segment x quarter x channel whose spend or leads differ"""
    out = []
    for seg in after:
        for q in quarters:
            for ch, cell in after[seg][q].items():
                old = before.get(seg, {}).get(q, {}).get(ch, {})
                out += ["%s %s %s %s: %s -> %s" % (q, seg, ch, k, old.get(k, 0), cell[k])
                        for k in ("spend", "leads") if abs(old.get(k, 0) - cell[k]) > 0.001]
    return out


def totals(real, quarters):
    cells = [real[s][q][c] for s in real for q in quarters if q in real[s] for c in real[s][q]]
    return "spend $%s | leads %s | opps %s | revenue $%s" % tuple(
        format(round(sum(c[k] for c in cells)), ",") for k in ("spend", "leads", "opps", "revenue"))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    a, b = page_data(sys.argv[1]), page_data(sys.argv[2] if len(sys.argv) > 2 else paths.DASHBOARD)
    if not a or not b:
        sys.exit("one of the pages holds no data")
    A, B = a["REAL_DATA"], b["REAL_DATA"]
    print("  data through %s -> %s" % (a["CUTOFF"], b["CUTOFF"]))
    print("  before  " + totals(A, a["QUARTERS"]))
    print("  after   " + totals(B, b["QUARTERS"]))
    closed = [q for q in b["QUARTERS"] if W.is_closed(q) and q in a["QUARTERS"]]
    for q in b["QUARTERS"]:
        if q not in closed:
            print("  open %s  %s" % (q, totals(B, [q])))
    bad = changed(A, B, closed)
    for line in bad:
        print("  CHANGED " + line)
    print("  closed quarters (%s): spend and leads %s" % (", ".join(closed) or "none", "CHANGED" if bad else "unchanged"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
