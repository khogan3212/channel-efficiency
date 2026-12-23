#!/usr/bin/env python3
"""Split ad spend by segment, keeping its conversion point and ad format.

SPEND FOLLOWS THE LEADS: each campaign's spend in a quarter is divided across segments the way that campaign's own
leads in that quarter were. A campaign that drew Commercial and Self-serve leads splits its spend the same way, so
spend by segment and leads by segment describe the same people. A campaign with no leads in the quarter goes to one
segment: the token in its name, then the hand map, then a keyword, then the channel default.

Working per quarter matters for the lock: a closed quarter depends only on its own spend and its own leads.

Writes spend_detail (quarter grain, conversion point still from the landing page), spend_month_detail, spend (segment x
channel x quarter) and format_spend."""
import os
from collections import defaultdict

import config
import money
import paths
from attribution import nz


def seg_of(channel, campaign):
    name = nz(campaign)
    parts, pos = name.split(config.TAXONOMY["separator"]), config.TAXONOMY["segment_position"]
    if len(parts) > pos and parts[pos] in config.TAXONOMY["tokens"]:
        return config.TAXONOMY["tokens"][parts[pos]]
    if (channel, name) in config.CAMPAIGN_SEGMENT:
        return config.CAMPAIGN_SEGMENT[(channel, name)]
    return next((seg for key, seg in config.SEGMENT_KEYWORDS if key in name), None) or config.CHANNEL_DEFAULT_SEGMENT[channel]


def lead_mix(lead_rows):
    """(channel, campaign, quarter) -> {segment: leads}"""
    mix = defaultdict(lambda: defaultdict(int))
    for r in lead_rows:
        mix[(r["ch"], nz(r["camp"]), r["q"])][r["seg"]] += r["leads"]
    return mix


def seg_split(mix, channel, campaign, quarter):
    return mix.get((channel, nz(campaign), quarter)) or {seg_of(channel, campaign): 1}


def nest(rows, keys, val="spend"):
    """rows -> {a: {b: {c: sum}}}, rounded to the cent"""
    out = {}
    for r in rows:
        d = out
        for k in keys[:-1]:
            d = d.setdefault(r[k], {})
        d[r[keys[-1]]] = round(d.get(r[keys[-1]], 0) + r[val], 2)
    return out


def run(spend_rows, lead_rows, out_dir, suffix):
    mix = lead_mix(lead_rows)
    detail, monthly = defaultdict(int), defaultdict(int)          # cents
    unmatched = 0.0
    for r in spend_rows:
        if (r["ch"], nz(r["camp"]), r["q"]) not in mix:
            unmatched += r["spend"]
        for seg, amt in money.split(r["spend"], seg_split(mix, r["ch"], r["camp"], r["q"])).items():
            c = round(amt * 100)
            detail[(r["ch"], seg, r["camp"], r["cp"], r["fmt"], r["q"])] += c
            monthly[(r["ch"], seg, r["camp"], r["month"])] += c
    rows = [dict(zip(("ch", "seg", "camp", "cp", "fmt", "q"), k), spend=v / 100)
            for k, v in sorted(detail.items(), key=lambda kv: (-kv[1], kv[0]))]

    def out(name, obj):
        paths.jdump(obj, os.path.join(out_dir, name + suffix + ".json"))
    out("spend_detail", rows)
    out("spend_month_detail", [dict(zip(("ch", "seg", "camp", "month"), k), spend=v / 100) for k, v in sorted(monthly.items())])
    out("spend", nest(rows, ("seg", "ch", "q")))
    out("format_spend", nest(rows, ("seg", "ch", "fmt")))
    print("  spend split: %d rows, $%s; $%s had no leads that quarter and used the campaign name" % (
        len(rows), format(round(sum(r["spend"] for r in rows)), ","), format(round(unmatched), ",")))
    return rows


def main():
    run(paths.jload(paths.build("spend_raw_new.json")), paths.jload(paths.build("lead_detail_new.json")), paths.BUILD, "_new")


if __name__ == "__main__":
    main()
