#!/usr/bin/env python3
"""Freeze the closed history once, before the first live build.
  python3 freeze_history.py 2024-12-31 --as-of 2025-03-31
Runs the same rules over everything up to that day, as the sources stood on the as-of date, and writes the results to
frozen_snapshot/. From then on the past is data, not code: a later rule change moves only the live window.
Also snapshots the frozen quarters' members, because the first live quarter looks back 90 days into them."""
import argparse
import os
from datetime import date

import cm_convspend
import cm_etl_forward
import cm_finance_forward
import data_window as W
import load_spend
import member_lock
import paths


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("through", type=date.fromisoformat)
    ap.add_argument("--as-of", type=date.fromisoformat, required=True)
    a = ap.parse_args()
    if W.locked_through():
        raise SystemExit("history is already frozen through %s" % W.locked_through())
    if W.q_bounds(W.qlabel(a.through))[1] != a.through:
        raise SystemExit("%s is not the last day of a quarter" % a.through)
    if not a.through < a.as_of < W.today():
        raise SystemExit("the as-of date must fall after %s and before today" % a.through)
    lo = W.hist_start()
    spend = load_spend.rows_for(lo, a.through)
    touches = cm_etl_forward.run(lo, a.through, a.as_of, spend, paths.FROZEN, "")
    cm_convspend.run(spend, paths.jload(os.path.join(paths.FROZEN, "lead_detail.json")), paths.FROZEN, "")
    credit = paths.jload(os.path.join(paths.FROZEN, "acct_credit.json"))
    customers, _ = cm_finance_forward.build_customers(lo, a.through, a.as_of, touches, credit, {})
    paths.jdump(dict(sorted(customers.items())), os.path.join(paths.FROZEN, "customer_ledger.json"))
    for name in ("touches", "acct_credit"):          # working files, superseded by the ledger and the member snapshots
        os.remove(os.path.join(paths.FROZEN, name + ".json"))
    for q in W.quarters(lo, a.through):
        print("  member snapshot %s: %d" % (q, member_lock.save(q, touches, a.as_of)))
    W.write_lock_state({"locked_through": a.through.isoformat(), "locked_quarters": []})
    print("  frozen %s to %s: %d customers in the ledger" % (lo, a.through, len(customers)))


if __name__ == "__main__":
    main()
