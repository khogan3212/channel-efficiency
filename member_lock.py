"""Quarter LOCK for leads. A locked quarter's campaign members are snapshotted once (lock_quarter.py ->
locked/members_<Q>.json) and every refresh reads the snapshot instead of the live row for any member whose lead date
falls in a locked quarter:
  - attributes are frozen: UTMs, channel, segment, conversion point, format, account, contact
  - membership is frozen: a member that newly appears in a locked quarter is ignored, one that disappears is kept
Outcomes are NOT locked: opportunity stage, wins, pipeline and revenue keep accruing on the locked leads."""
import glob
import os
from datetime import date

import data_window as W
import paths


def snapshots():
    out = {}
    for p in sorted(glob.glob(os.path.join(paths.LOCKED, "members_*.json"))):
        d = paths.jload(p)
        if not W.is_closed(d["quarter"]):          # a stray file does not lock anything, data_lock.json does
            continue
        out[d["quarter"]] = {r["id"]: dict(r, date=date.fromisoformat(r["date"])) for r in d["rows"]}
    return out


def save(quarter, touches, locked_on):
    rows = [dict(t, date=t["date"].isoformat()) for t in sorted(touches, key=lambda t: t["id"]) if t["q"] == quarter]
    paths.jdump({"quarter": quarter, "locked_on": locked_on.isoformat(), "rows": rows},
                os.path.join(paths.LOCKED, "members_%s.json" % quarter.replace(" ", "_")))
    return len(rows)


def apply(touches, created_lo):
    """touches: resolved live rows. Returns them with every locked-quarter member replaced by its snapshot.
    created_lo: the caller's own lower bound, so the snapshot does not add rows it would not have asked for."""
    snap = snapshots()
    if not snap:
        return touches
    owner = {mid: q for q, rows in snap.items() for mid in rows}
    out, seen = [], set()
    for t in touches:
        if t["id"] in owner:                       # locked, including a live row whose date moved OUT of the quarter
            out.append(snap[owner[t["id"]]][t["id"]])
            seen.add(t["id"])
        elif t["q"] not in snap:                   # open quarter
            out.append(t)
        # else: a new arrival into a locked quarter -> ignored
    for mid, q in owner.items():                   # deleted or re-tagged in the CRM since -> kept
        if mid not in seen and snap[q][mid]["created"] >= created_lo.isoformat():
            out.append(snap[q][mid])
    return sorted(out, key=lambda t: t["id"])
