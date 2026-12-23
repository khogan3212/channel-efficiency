#!/usr/bin/env python3
"""Merge the FROZEN past (frozen_snapshot/) with the live window (*_new) into the base files the build reads.
No methodology here, only plumbing:
  - per-quarter files: the quarters are disjoint, so past rows are copied as they are and new rows appended
  - window totals (same segment x channel x key on both sides): past + live
  - record lists: concatenated
Always reads the immutable snapshot plus fresh *_new files, so it can be re-run safely."""
import os

import paths

CONCAT = ["opp_detail", "lead_detail", "spend_detail", "spend_month_detail"]
DEEP = ["spend", "format_spend", "format_data"]


def deep_add(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = deep_add(a[k], v) if k in a else v
        return out
    s = a + b
    return round(s, 2) if isinstance(s, float) else s


def pair(name):
    return paths.jload(os.path.join(paths.FROZEN, name + ".json")), paths.jload(paths.build(name + "_new.json"))


def merge_keyed(rows, keys):
    agg = {}
    for r in rows:
        k = tuple(r[x] for x in keys)
        agg[k] = {f: (v if f in keys else agg[k][f] + v) for f, v in r.items()} if k in agg else dict(r)
    return [agg[k] for k in sorted(agg)]


def merge_csv(name):
    def lines(p):
        with open(p, encoding="utf-8") as f:
            return f.read().splitlines()
    old, new = lines(os.path.join(paths.FROZEN, name + ".csv")), lines(paths.build(name + "_new.csv"))
    if old[0] != new[0]:
        raise SystemExit("%s: the frozen and live files have different columns" % name)
    with open(paths.build(name + ".csv"), "w", encoding="utf-8") as f:
        f.write("\n".join(old + new[1:]) + "\n")
    return len(old) + len(new) - 2


def main():
    print("  phase3 rows: %d" % merge_csv("phase3"))
    old, new = pair("convpoint")
    paths.jdump(merge_keyed(old + new, ("seg", "ch", "cp")), paths.build("convpoint.json"))
    for name in CONCAT:
        old, new = pair(name)
        paths.jdump(old + new, paths.build(name + ".json"))
    for name in DEEP:
        paths.jdump(deep_add(*pair(name)), paths.build(name + ".json"))
    print("  merged: convpoint, " + ", ".join(CONCAT + DEEP))


if __name__ == "__main__":
    main()
