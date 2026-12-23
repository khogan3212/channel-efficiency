#!/usr/bin/env python3
"""Realized and expected revenue from finance actuals, per segment x channel.
 Managed customers    = accounts with a credited opportunity. Segment, channel and tier are the opportunity's own.
 Self-serve customers = accounts with no recent opportunity whose first spend came 0 to 90 days after a paid form fill.
                        The EARLIEST such form fill gets the credit: it is the one that brought the account in.
 Win-backs            = older customers who return after a gap of $0 months. Only revenue after the return counts.

 realized = revenue actually booked since acquisition         run-rate = realized / months with revenue (active only)
 expected = run-rate x remaining lifetime. The page computes it live from the calculator's lifetime assumption.

Customers acquired in the frozen history are carried in frozen_snapshot/customer_ledger.json: who they are and what they
had booked by then never changes, and what they pay in the live window is added here. A booked quarter therefore holds
the revenue of every paid-acquired customer still paying, whenever they were acquired."""
import os
from collections import defaultdict
from datetime import date, timedelta

import attribution as A
import config
import data_window as W
import paths
import sources


def month_index(m):
    return int(m[:4]) * 12 + int(m[5:7])


def activation(series):
    """First month of the current spell: the first paid month, or the latest one that follows a long enough gap."""
    paid = sorted(m for m, v in series.items() if v > 0)
    if not paid:
        return None
    act = paid[0]
    for prev, cur in zip(paid, paid[1:]):
        if month_index(cur) - month_index(prev) > config.WINBACK_GAP_MONTHS:
            act = cur
    return act


def load_revenue(last_month):
    series, first = defaultdict(dict), {}
    for r in sources.revenue_monthly(last_month):
        # whole dollars per account and month, so every total downstream is a sum of the same integers
        series[r["account_id"]][r["month"]] = series[r["account_id"]].get(r["month"], 0) + round(float(r["revenue"]))
        if r["first_spend_date"]:
            first[r["account_id"]] = date.fromisoformat(r["first_spend_date"])
    return series, first


def acquired_on(first, series, lo, hi):
    """Acquisition date inside [lo, hi], or None: a first spend in the window, or a win-back in the window."""
    if not first:
        return None
    if lo <= first <= hi:
        return first
    act = activation(series)
    if first < lo and act and date.fromisoformat(act + "-01") >= lo and act > W.mlabel(first):
        return date.fromisoformat(act + "-01")
    return None


def classify(lo, hi, as_of, touches, credit, first, ledger):
    """{account: customer} for the frozen ledger plus every account the live window ties to a paid touch."""
    out = {a: dict(c) for a, c in ledger.items()}            # first classification wins
    for a, c in credit.items():
        out.setdefault(a, {k: c[k] for k in ("seg", "ch", "cp", "camp", "match")})
    # any new-business opportunity created or closed in the window means a rep owns the account
    managed = set()
    for o in sources.opportunities(as_of):
        closed = o["close_date"]
        if A.opp_segment(o["record_type"]) and not A.is_test_record(o["name"]) and (
                lo <= A.local_date(o["created_date"]) <= hi or (closed and lo <= date.fromisoformat(closed) <= hi)):
            managed.add(o["account_id"])
    for t in sorted(touches, key=lambda t: (t["date"], t["id"])):          # oldest first: the first match is kept
        a, fs = t["acct"], first.get(t["acct"])
        if not fs or t["workflow"] or a in managed or a in out:
            continue
        if t["date"] <= fs <= t["date"] + timedelta(days=config.TIE_WINDOW_DAYS):
            out[a] = {"seg": config.SELF_SERVE, "ch": t["ch"], "cp": t["cp"], "camp": t["camp"], "match": "self-serve",
                      "src": t["src"], "med": t["med"]}
    return out


def build_customers(lo, hi, as_of, touches, credit, ledger):
    last = W.last_complete_month_end(hi)                     # a month still running is not fully booked
    series, first = load_revenue(W.mlabel(last))
    frozen_end = W.mlabel(lo - timedelta(days=1))
    customers = classify(lo, hi, as_of, touches, credit, first, ledger)
    for a, c in customers.items():
        live = series.get(a, {})
        c["acquired"] = c.get("acquired") or (lambda d: d and d.isoformat())(acquired_on(first.get(a), live, lo, hi))
        booked = dict(c.get("booked", {}))                   # frozen months, exactly as they were
        if c["acquired"]:
            for m, v in live.items():
                if m > frozen_end and m >= c["acquired"][:7] and v > 0:
                    booked[m] = v
        c["booked"] = dict(sorted(booked.items()))
    return customers, last


def tier_index(match):
    return {"primary": 1, "influenced": 2}.get(match)        # slot 0 is the total


def write_finance(customers, last):
    names = sources.account_names()
    recent = [m for m in W.months(date(last.year - 1, last.month, 1), last)][-config.ACTIVE_RECENT_MONTHS:]
    cohort = lambda: {k + s: 0 for s in ("", "_p", "_i") for k in ("runrate", "tenwsum", "active", "churned")}
    R, C, conv, trend = {}, {}, {}, {}
    rev_detail, self_detail = [], []
    for a in sorted(customers):
        c = customers[a]
        total = sum(c["booked"].values())
        if not c["acquired"] or total <= 0:
            continue
        seg, ch, cp, slot = c["seg"], c["ch"], c["cp"], tier_index(c["match"])
        slots = [0] + ([slot] if slot else [])
        sfx = [""] + ([{1: "_p", 2: "_i"}[slot]] if slot else [])
        tenure = len(c["booked"])
        active = any(c["booked"].get(m) for m in recent)
        runrate = round(total / tenure) if active else 0
        acq_m, acq_q = c["acquired"][:7], W.q_of_month(c["acquired"][:7])

        def month(m):
            return trend.setdefault(seg, {}).setdefault(
                m, {k + s: 0 for s in ("", "_p", "_i") for k in ("realized", "runrate", "tenwsum")})

        for m, v in c["booked"].items():
            q = W.q_of_month(m)
            for i, s in zip(slots, sfx):
                R.setdefault(seg, {}).setdefault(ch, {}).setdefault(q, [0, 0, 0])[i] += v
                month(m)["realized" + s] += v
        for i in slots:
            conv.setdefault(seg, {}).setdefault(ch, {}).setdefault(cp, [0, 0, 0])[i] += total
        cell = C.setdefault(seg, {}).setdefault(ch, {}).setdefault(acq_q, cohort())
        for s in sfx:
            cell["active" + s] += active
            cell["churned" + s] += not active
            cell["runrate" + s] += runrate
            cell["tenwsum" + s] += runrate * tenure
            month(acq_m)["runrate" + s] += runrate
            month(acq_m)["tenwsum" + s] += runrate * tenure
        status, name = "Active" if active else "Churned", names.get(a, a)
        rev_detail.append({"id": a, "n": name, "seg": seg, "ch": ch, "cp": cp, "camp": c["camp"], "match": c["match"],
                           "realized": total, "rm": c["booked"], "runrate": runrate, "tenure": tenure,
                           "expected": round(runrate * max(0, config.ECONOMICS[seg]["life"] - tenure)),
                           "st": status, "q": acq_q, "m": acq_m})
        if seg == config.SELF_SERVE:
            self_detail.append({"n": name, "seg": seg, "ch": ch, "src": c.get("src", ""), "med": c.get("med", ""),
                                "camp": c["camp"], "cp": cp, "rev": total, "st": status, "q": acq_q, "m": acq_m})
    finance = {s: {ch: {"R": R[s][ch], "C": C.get(s, {}).get(ch, {})} for ch in sorted(R[s])} for s in sorted(R)}
    rev_detail.sort(key=lambda r: (-(r["realized"] + r["expected"]), r["n"]))
    self_detail.sort(key=lambda r: (-r["rev"], r["n"]))
    for name, obj in [("finance", finance), ("conv_finance", conv), ("trend_rev", trend),
                      ("rev_detail", rev_detail), ("self_detail", self_detail)]:
        paths.jdump(obj, paths.build(name + ".json"))
    for s in config.segment_keys():
        rows = [r for r in rev_detail if r["seg"] == s]
        print("  %-5s customers %3d (%d active) | realized $%s" % (
            s, len(rows), sum(r["st"] == "Active" for r in rows), format(sum(r["realized"] for r in rows), ",")))


def main():
    lo, hi = W.window_start(), W.cutoff()
    touches = [dict(t, date=date.fromisoformat(t["date"])) for t in paths.jload(paths.build("touches_new.json"))]
    ledger = paths.jload(os.path.join(paths.FROZEN, "customer_ledger.json"))
    customers, last = build_customers(lo, hi, hi, touches, paths.jload(paths.build("acct_credit_new.json")), ledger)
    write_finance(customers, last)


if __name__ == "__main__":
    main()
