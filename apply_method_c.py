#!/usr/bin/env python3
"""METHOD C: conversion-point SPEND follows the CRM campaign type, the same field that gives leads and opportunities their
conversion point. (Method A read it from the landing page, method B from the ad name; both disagreed with the leads.)
Runs after the merge over ALL quarters, so frozen and live quarters use one method without re-freezing anything.

For each channel x segment x campaign x quarter, spend is redistributed by the conversion points of its leads:
  tier 1  the campaign's leads in that segment, else the campaign's leads in any segment
  tier 2  the channel's lead mix that quarter
  tier 3  the channel had no leads at all: keep the landing-page conversion point
Segment, channel, quarter and ad-format totals are unchanged to the cent.

Rewrites spend_detail.json and writes conv_spend.json. A checksum stamp lets the build notice a later overwrite."""
import hashlib
from collections import defaultdict

import money
import paths
from attribution import nz
from cm_convspend import nest


def redistribute(spend_rows, lead_rows):
    seg_mix, camp_mix, chan_mix = (defaultdict(lambda: defaultdict(int)) for _ in range(3))
    for r in lead_rows:
        seg_mix[(r["ch"], r["seg"], nz(r["camp"]), r["q"])][r["cp"]] += r["leads"]
        camp_mix[(r["ch"], nz(r["camp"]), r["q"])][r["cp"]] += r["leads"]
        chan_mix[(r["ch"], r["q"])][r["cp"]] += r["leads"]

    # the landing-page split is discarded first, so each campaign x format is divided once and rounding stays small
    pool = defaultdict(lambda: defaultdict(int))
    for r in spend_rows:
        pool[(r["ch"], r["seg"], r["camp"], r["fmt"], r["q"])][r["cp"]] += round(r["spend"] * 100)
    out, tiers = defaultdict(int), {1: 0, 2: 0, 3: 0}
    for (ch, seg, camp, fmt, q), landing in pool.items():
        mix = seg_mix.get((ch, seg, nz(camp), q)) or camp_mix.get((ch, nz(camp), q))
        tier = 1 if mix else 2
        mix = mix or chan_mix.get((ch, q))
        total = sum(landing.values())
        parts = money.split(total / 100, mix) if mix else {cp: c / 100 for cp, c in landing.items() if c}
        tiers[tier if mix else 3] += total
        for cp, amt in parts.items():
            out[(ch, seg, camp, cp, fmt, q)] += round(amt * 100)
    rows = [dict(zip(("ch", "seg", "camp", "cp", "fmt", "q"), k), spend=v / 100)
            for k, v in sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))]
    return rows, {k: v / 100 for k, v in tiers.items()}


def checksum():
    with open(paths.build("spend_detail.json"), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    rows, tiers = redistribute(paths.jload(paths.build("spend_detail.json")), paths.jload(paths.build("lead_detail.json")))
    paths.jdump(rows, paths.build("spend_detail.json"))
    paths.jdump(nest(rows, ("seg", "ch", "cp")), paths.build("conv_spend.json"))
    with open(paths.build("method_c.stamp"), "w") as f:
        f.write(checksum())
    print("  method C: by campaign $%s | by channel mix $%s | landing page kept $%s" % tuple(
        format(round(tiers[t]), ",") for t in (1, 2, 3)))


if __name__ == "__main__":
    main()
