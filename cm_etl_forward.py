#!/usr/bin/env python3
"""Leads and opportunities for the live window.
 LEADS = paid campaign members with a response date in the window. Segment = who the lead was routed to.
 OPPS  = new-business opportunities created in the window whose ACCOUNT had paid activity in the 90 days before.
         Each opportunity is credited once, at a tier: primary, account-only or influenced (attribution.tie_opp).
 Writes phase3 (segment x quarter x channel), convpoint, opp_detail, lead_detail, format_data, plus the touches and
 account credits the finance step reuses."""
import os
from collections import defaultdict
from datetime import timedelta

import attribution as A
import config
import data_window as W
import member_lock
import paths
import sources

COUNTS = ["leads", "opps", "wins", "pipeline", "revenue", "opps_p", "wins_p", "pipeline_p", "opps_i", "wins_i", "pipeline_i"]
HEADER = "Line,Quarter,Channel,Leads,Opps,Wins,Pipeline,Revenue,Opps_p,Wins_p,Pipeline_p,Opps_i,Wins_i,Pipeline_i"
TIER_SUFFIX = {"primary": "_p", "influenced": "_i"}      # account-only = total minus the other two


def resolve(row, formats):
    """One raw campaign member -> one touch with every rule applied, or None if it is not a paid touch."""
    # The member's own UTMs are point in time. The contact's are overwritten by later visits, so they are the fallback.
    pre = "" if row["utm_source"] else "contact_"
    src, med, utm, content, term = (row[pre + "utm_" + f] for f in ("source", "medium", "campaign", "content", "term"))
    ch = A.channel_of(src, med)
    d = A.local_date(row["responded_date"] or row["created_date"])
    if not ch or not d:
        return None
    camp = (utm or row["campaign_name"]).strip()
    return {"id": row["id"], "created": row["created_date"][:10], "date": d, "q": W.qlabel(d), "ch": ch,
            "seg": A.route_segment(row["routed_team"], row["routed_rep"], row["id"]),
            "cp": A.cpoint(row["campaign_type"]), "fmt": formats.of(ch, camp, content, W.qlabel(d)),
            "workflow": A.is_workflow(src, med), "acct": row["account_id"], "contact": row["contact_id"],
            "src": src, "med": med, "camp": camp, "content": content, "term": term}


def run(lo, hi, as_of, spend_rows, out_dir, suffix):
    tie_lo = lo - timedelta(days=config.TIE_WINDOW_DAYS)
    formats = A.Formats(spend_rows, sources.ad_formats())
    touches = [t for t in (resolve(r, formats) for r in sources.campaign_members(tie_lo, as_of)) if t]
    touches = [t for t in member_lock.apply(touches, tie_lo) if tie_lo <= t["date"] <= hi]

    res = defaultdict(lambda: dict.fromkeys(COUNTS, 0))      # (seg, q, ch)
    mat = defaultdict(lambda: dict.fromkeys(COUNTS, 0))      # (seg, ch, cp)

    # ---- leads ----
    fmtlead = {}
    lead_agg = defaultdict(int)
    for t in touches:
        if t["date"] < lo or t["workflow"]:                  # the look-back only feeds the tie; a signal is not a lead
            continue
        res[(t["seg"], t["q"], t["ch"])]["leads"] += 1
        mat[(t["seg"], t["ch"], t["cp"])]["leads"] += 1
        f = fmtlead.setdefault(t["seg"], {}).setdefault(t["ch"], {})
        f[t["fmt"]] = f.get(t["fmt"], 0) + 1
        lead_agg[tuple(t[k] for k in ("seg", "ch", "cp", "fmt", "camp", "src", "med", "q", "term", "content"))] += 1

    # ---- opportunities ----
    by_acct = defaultdict(list)
    for t in touches:
        if t["acct"]:
            by_acct[t["acct"]].append(t)
    primary = sources.primary_contacts()
    opp_detail, credit, tiers, n_opps = [], {}, defaultdict(int), 0
    for o in sources.opportunities(as_of):
        seg, created = A.opp_segment(o["record_type"]), A.local_date(o["created_date"])
        if not seg or A.is_test_record(o["name"]) or not lo <= created <= hi:
            continue
        n_opps += 1
        tied = A.tie_opp(by_acct.get(o["account_id"], []), created, primary.get(o["id"], set()))
        if not tied:
            continue
        tier, t = tied
        tiers[tier] += 1
        amt = round(A.monthly_value(o["total_amount"], o["monthly_budget"], o["contract_start"], o["contract_end"]))
        won, q = "won" in o["stage"].lower(), W.qlabel(created)
        for cell in (res[(seg, q, t["ch"])], mat[(seg, t["ch"], t["cp"])]):
            for sfx in ("", TIER_SUFFIX.get(tier)):
                if sfx is None:
                    continue
                cell["opps" + sfx] += 1
                cell["pipeline" + sfx] += amt
                if won:
                    cell["wins" + sfx] += 1
            if won:
                cell["revenue"] += amt
        opp_detail.append({"n": o["name"], "seg": seg, "ch": t["ch"], "cp": t["cp"], "src": t["src"], "med": t["med"],
                           "term": t["term"], "content": t["content"], "camp": t["camp"], "match": tier, "amt": amt,
                           "st": o["stage"], "q": q, "m": W.mlabel(created),
                           "fmt": A.tie_format(t, by_acct[o["account_id"]], created)})
        # one credit per account for the finance step: strongest tier, then the newest opportunity
        rank = (A.MATCH_RANK[tier], created.isoformat(), o["id"])
        if o["account_id"] not in credit or rank > tuple(credit[o["account_id"]]["rank"]):
            credit[o["account_id"]] = {"rank": rank, "seg": seg, "ch": t["ch"], "cp": t["cp"], "camp": t["camp"], "match": tier}

    # ---- output ----
    def out(name, obj):
        paths.jdump(obj, os.path.join(out_dir, name + suffix + ".json"))

    order = {s: i for i, s in enumerate(config.segment_keys())}
    lines = [HEADER]
    for seg, q, ch in sorted(res, key=lambda k: (order[k[0]], config.CHANNELS.index(k[2]), W.q_sort(k[1]))):
        lines.append('%s,%s,"%s",%s' % (seg, q, ch, ",".join(str(res[(seg, q, ch)][k]) for k in COUNTS)))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "phase3%s.csv" % suffix), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    out("convpoint", [dict({"seg": k[0], "ch": k[1], "cp": k[2]}, **v) for k, v in sorted(mat.items())])
    out("opp_detail", sorted(opp_detail, key=lambda o: (-o["amt"], o["n"], o["m"])))
    keys = ("seg", "ch", "cp", "fmt", "camp", "src", "med", "q", "term", "content")
    out("lead_detail", [dict(zip(keys, k), leads=v) for k, v in sorted(lead_agg.items(), key=lambda kv: (-kv[1], kv[0]))])
    out("format_data", fmtlead)
    out("acct_credit", credit)
    out("touches", [dict(t, date=t["date"].isoformat()) for t in touches])

    leads = sum(lead_agg.values())
    print("  leads %d | new-business opps %d, tied %d (%s)" % (
        leads, n_opps, len(opp_detail), ", ".join("%s %d" % (k, tiers[k]) for k in A.MATCH_RANK)))
    return touches


def main():
    run(W.window_start(), W.cutoff(), W.cutoff(), paths.jload(paths.build("spend_raw_new.json")), paths.BUILD, "_new")
    paths.jdump({"cutoff": W.cutoff().isoformat()}, paths.build("built_for.json"))      # lock_quarter.py checks this


if __name__ == "__main__":
    main()
