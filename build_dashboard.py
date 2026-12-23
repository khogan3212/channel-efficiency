#!/usr/bin/env python3
"""Fill the dashboard template with the data in build/ and write one self-contained page.
The template holds no data and no business rule: each block is a line  var NAME = null;  // @data  and is replaced here.
Every substitution must match exactly once, so a template that drifted from this script fails instead of shipping a
half-filled page."""
import csv
import html
import json
import os
import re
import sys

import apply_method_c
import config
import data_window as W
import paths

FIELDS = ["leads", "opps", "wins", "pipeline"]
SPLIT = ["opps", "wins", "pipeline", "revenue"]              # also stored as _p (primary) and _i (influenced)


def md_to_html(md):
    def inline(t):
        t = html.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        return re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    lines, out, i = md.split("\n"), [], 0
    item = r"^\s*(-|\d+\.)\s+"
    while i < len(lines):
        s = lines[i].strip()
        head = re.match(r"^(#{1,3}) (.+)", s)
        if not s:
            i += 1
        elif head:
            out.append("<h%d>%s</h%d>" % (len(head[1]), inline(head[2]), len(head[1])))
            i += 1
        elif s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([inline(c.strip()) for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (
                "".join("<th>%s</th>" % c for c in rows[0]),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows[2:])))
        elif re.match(item, s):
            tag, items = "ul" if s[0] == "-" else "ol", []
            while i < len(lines) and re.match(item, lines[i]):
                items.append("<li>%s</li>" % inline(re.sub(item, "", lines[i])))
                i += 1
            out.append("<%s>%s</%s>" % (tag, "".join(items), tag))
        else:
            out.append("<p>%s</p>" % inline(s))
            i += 1
    return "\n".join(out)


def methodology():
    with open(os.path.join(paths.CODE, "METHODOLOGY.md"), encoding="utf-8") as f:
        md = f.read()
    meaning = {"primary": "The opportunity's primary contact filled a paid form",
               "account-only": "Somebody else at the account filled a paid form",
               "influenced": "The account only shows workflow signals"}
    credit = "\n".join(["| Tier | Meaning | Credit |", "| --- | --- | --- |"] +
                       ["| %s | %s | %d%% |" % (t, meaning[t], round(c * 100)) for t, c in config.CREDIT.items()])
    for key, value in {"tie_days": config.TIE_WINDOW_DAYS, "credit_table": credit, "winback_gap": config.WINBACK_GAP_MONTHS,
                       "lock_days": config.LOCK_DELAY_DAYS}.items():
        md = md.replace("{{%s}}" % key, str(value))
    return md_to_html(md)


def real_data(quarters):
    """segment -> quarter -> channel -> cell. Every combination exists, so the page never has to guess at a missing one."""
    blank = dict.fromkeys(["spend"] + FIELDS + ["revenue"] + [f + s for f in SPLIT for s in ("_p", "_i")], 0)
    out = {s: {q: {c: dict(blank) for c in config.CHANNELS} for q in quarters} for s in config.segment_keys()}
    with open(paths.build("phase3.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cell = out[r["Line"]][r["Quarter"]][r["Channel"]]
            for f_ in FIELDS:
                cell[f_] += int(r[f_.capitalize()])
            for f_ in ("opps", "wins", "pipeline"):
                for s in ("_p", "_i"):
                    cell[f_ + s] += int(r[f_.capitalize() + s])
    for seg, chans in paths.jload(paths.build("spend.json")).items():
        for ch, by_q in chans.items():
            for q, v in by_q.items():
                out[seg][q][ch]["spend"] = v
    for seg, chans in paths.jload(paths.build("finance.json")).items():       # booked revenue, from finance not from the CRM
        for ch, parts in chans.items():
            for q, (total, prim, infl) in parts["R"].items():
                out[seg][q][ch].update(revenue=total, revenue_p=prim, revenue_i=infl)
    return out


def blocks():
    with open(paths.build("method_c.stamp")) as f:
        if f.read().strip() != apply_method_c.checksum():
            raise SystemExit("spend_detail.json changed after apply_method_c.py ran: run ./build_forward.sh again")
    lo, hi = W.hist_start(), W.cutoff()
    quarters = W.quarters(lo, hi)
    finance = paths.jload(paths.build("finance.json"))
    out = {
        "CFG": config.for_dashboard(), "CUTOFF": hi.isoformat(), "QUARTERS": quarters, "MONTHS": W.months(lo, hi),
        "IS_SAMPLE": os.path.realpath(paths.SOURCE) == os.path.realpath(os.path.join(paths.CODE, "sample_data")),
        "REAL_DATA": real_data(quarters),
        "FIN": {s: {c: {q: {k: v for k, v in cell.items() if k.startswith(("active", "churned"))} for q, cell in p["C"].items()}
                    for c, p in chans.items()} for s, chans in finance.items()},
        "TREND_REV": {s: {m: {k: v for k, v in r.items() if k.startswith("realized")} for m, r in sorted(ms.items())}
                      for s, ms in paths.jload(paths.build("trend_rev.json")).items()},
    }
    for var in ("OPP_DETAIL", "LEAD_DETAIL", "SPEND_DETAIL", "REV_DETAIL", "SELF_DETAIL",
                "SPEND_MONTHLY", "SPEND_MONTHLY_CH", "SPEND_STAGE_MO", "SPEND_STAGE_MO_CH"):
        out[var] = paths.jload(paths.build(var.lower() + ".json"))
    return out


def render(template, data, methodology_html):
    def sub(page, old, new):
        if page.count(old) != 1:
            raise SystemExit("template: expected one match for %r, found %d" % (old, page.count(old)))
        return page.replace(old, new)
    page = sub(template, "<!--METHODOLOGY_HTML-->", methodology_html)
    for var, value in data.items():
        # "</" would end the script element, whatever string it sits in
        js = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\!--")
        page = sub(page, "var %s = null;  // @data" % var, "var %s = %s;  // @data" % (var, js))
    if "= null;  // @data" in page:
        raise SystemExit("template: a data block was left empty")
    return page


def main():
    with open(paths.TEMPLATE, encoding="utf-8") as f:
        page = render(f.read(), blocks(), methodology())
    out = sys.argv[1] if len(sys.argv) > 1 else paths.DASHBOARD
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print("  wrote %s (%d KB)" % (os.path.basename(out), len(page) // 1024))


if __name__ == "__main__":
    main()
