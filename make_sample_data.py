#!/usr/bin/env python3
"""Writes sample_data/: an invented company's CRM, finance and ad-platform exports. Seeded, so every run is identical.
Nothing here is derived from real figures. The files carry the awkward cases on purpose: blank member UTMs, late
arrivals and CRM edits after a quarter closes, workflow signals without a form fill, campaigns with no leads,
customers who leave and come back, test records, and a channel with no spend feed."""
import csv
import json
import math
import os
import random
from datetime import date, datetime, timedelta

import paths

OUT = os.path.join(paths.CODE, "sample_data")      # always the bundled folder, never CHANNEL_EFF_SOURCE
SEED = 4107
START, END = date(2024, 4, 1), date(2025, 6, 30)
R = random.Random(SEED)

# platform, campaign, CRM campaign type, landing offer, segment mix, formats, $ per day, $ per lead, first day, last day
CAMPAIGNS = [
    ("google_ads", "na_ss_trial_bofu_brand", "Trial Signup", "Free Trial", {"SELF": .92, "COM": .08}, ["Text Ad"], 58, 74, START, END),
    ("google_ads", "Trial Signup Evergreen", "Trial Signup", "Free Trial", {"SELF": .85, "COM": .15}, ["Text Ad"], 41, 96, START, date(2024, 11, 30)),
    ("google_ads", "na_cm_demo_bofu_category", "Demo Request", "Demo Request", {"COM": .74, "SELF": .16, "ENT": .10}, ["Text Ad"], 149, 263, START, END),
    ("google_ads", "emea_cm_demo_bofu_category", "Demo Request", "Demo Request", {"COM": .81, "SELF": .19}, ["Text Ad"], 67, 318, date(2024, 8, 5), END),
    ("google_ads", "na_en_demo_bofu_platform", "Demo Form", "Demo Request", {"ENT": .77, "COM": .23}, ["Text Ad"], 121, 540, START, END),
    ("google_ads", "Legacy Search - Category", "Live Chat", "", {"COM": .66, "SELF": .34}, ["Text Ad"], 36, 205, START, date(2024, 12, 20)),
    ("linkedin", "na_en_guide_mofu_opsplaybook", "Guide Download", "Guide", {"ENT": .62, "COM": .38}, ["Lead Gen Form", "Single Image"], 164, 389, START, END),
    ("linkedin", "na_en_webinar_mofu_quarterly", "Webinar", "Webinar", {"ENT": .70, "COM": .30}, ["Single Image", "Video"], 92, 344, date(2024, 6, 10), END),
    ("linkedin", "emea_en_demo_bofu_platform", "Demo Request", "Demo Request", {"ENT": .88, "COM": .12}, ["Conversation Ad"], 107, 871, date(2024, 10, 1), END),
    ("linkedin", "na_cm_guide_mofu_benchmark", "Guide Download", "Guide", {"COM": .79, "ENT": .13, "SELF": .08}, ["Lead Gen Form", "Carousel"], 83, 226, START, END),
    ("linkedin", "na_en_story_tofu_customers", "Other", "", {"ENT": .8, "COM": .2}, ["Video"], 49, 1650, date(2025, 1, 6), END),
    ("meta", "na_cm_webinar_mofu_quarterly", "Partner Webinar", "Webinar", {"COM": .68, "SELF": .32}, ["Single Image", "Video"], 71, 158, START, END),
    ("meta", "na_ss_trial_bofu_lookalike", "Trial Signup", "Free Trial", {"SELF": .94, "COM": .06}, ["Carousel", "Single Image"], 52, 88, date(2024, 7, 15), END),
    ("meta", "na_cm_awareness_tofu_launch", "Other", "", {}, ["Video"], 38, 0, date(2025, 2, 3), date(2025, 4, 30)),
    ("programmatic", "na_cm_demo_bofu_retarget", "Demo Request", "Demo Request", {"COM": .71, "ENT": .29}, ["Display", "Native"], 88, 402, START, END),
    ("programmatic", "emea_cm_guide_mofu_benchmark", "Guide Download", "Guide", {"COM": .83, "SELF": .17}, ["Display"], 44, 271, date(2024, 9, 2), END),
    ("programmatic", "na_en_awareness_tofu_accounts", "Other", "", {}, ["Display", "Video"], 57, 0, START, END),
]
OTHER_PAID = [("reddit", "paid-social", "na_cm_community_tofu_threads", "Live Chat", {"COM": .6, "SELF": .4}),
              ("ops-weekly", "sponsored-email", "na_en_newsletter_mofu_opsweekly", "Guide Download", {"ENT": .5, "COM": .5})]
UTM = {"google_ads": ("google", "cpc"), "linkedin": ("linkedin", "paid-social"), "meta": ("facebook", "paid-social"),
       "programmatic": ("display-network", "paid-display")}
CHANNEL = {"linkedin": "LinkedIn Ads", "programmatic": "Programmatic"}
WORDS_A = "Amber Birch Cobalt Dune Elm Fjord Garnet Harbor Indigo Juniper Kestrel Larch Maple Nimbus Ochre Pebble Quartz Russet Sable Tidal Umber Vesper Willow Yarrow Zephyr Latest Contest".split()
WORDS_B = "Freight Dental Robotics Bakery Analytics Outfitters Payroll Studios Logistics Clinics Fabrication Learning Foods Security Hospitality Instruments Lending Textiles Software Energy Marine Kitchens Roofing Optics".split()
SEG_TEAM = {"ENT": ["Enterprise Sales", "Strategic Accounts"], "COM": ["Commercial Sales", "Growth Desk"], "SELF": ["", "", "Unassigned"]}
SEG_REP = {"ENT": "rep-102", "COM": "rep-101", "SELF": ""}


def poisson(mean):
    limit, k, p = math.exp(-mean), 0, 1.0
    while True:
        p *= R.random()
        if p <= limit:
            return k
        k += 1


def pick(weights):
    return R.choices(list(weights), list(weights.values()))[0]


def stamp(d):
    return "%sT%02d:%02d:00Z" % (d.isoformat(), R.randrange(24), R.randrange(60))


def main():
    names = [a + " " + b for a in WORDS_A for b in WORDS_B]
    R.shuffle(names)
    accounts, pool, contacts = [], {"ENT": [], "COM": [], "SELF": []}, {}

    def new_account(seg):
        i = len(accounts)
        a = {"id": "ACC%05d" % (i + 1), "name": names[i % len(names)] + ("" if i < len(names) else " %d" % (i // len(names) + 1))}
        accounts.append(a)
        pool[seg].append(a["id"])
        contacts[a["id"]] = []
        return a["id"]

    def new_contact(acct):
        c = "CON%05d" % (sum(len(v) for v in contacts.values()) + 1)
        contacts[acct].append(c)
        return c

    # ---- ad spend: weekday and seasonal shape plus noise ----
    spend, ad_ids = [], {"LinkedIn Ads": {}, "Programmatic": {}}
    creative = {}
    for plat, camp, _, offer, _, fmts, per_day, _, lo, hi in CAMPAIGNS:
        for j, f in enumerate(fmts):
            cid = "%s-%d" % ("cr" if plat == "linkedin" else "ad", 70000 + len(creative) * 37)
            creative[(camp, f)] = cid
            if plat in CHANNEL:
                ad_ids[CHANNEL[plat]][cid] = f
        d = lo
        while d <= hi:
            season = 1 + 0.18 * math.sin((d - START).days / 58.0) + (0.12 if d.year == 2025 else 0)
            day = per_day * season * (0.55 if d.weekday() >= 5 else 1.0) * R.uniform(0.75, 1.25)
            w = [1.0] if len(fmts) == 1 else [0.62, 0.38]
            for f, share in zip(fmts, w):
                spend.append([d.isoformat(), plat, camp, offer, f, "%.2f" % (day * share)])
            d += timedelta(days=1)
    spend.sort()

    # ---- campaign members ----
    members, touched = [], []

    def add_member(d, src, med, camp, ctype, seg, fmt_id, acct=None, created=None):
        acct = acct or (R.choice(pool[seg]) if pool[seg] and R.random() < 0.22 else new_account(seg))
        contact = R.choice(contacts[acct]) if contacts[acct] and R.random() < 0.35 else new_contact(acct)
        on_member = R.random() < 0.8
        utm = [src, med, camp, fmt_id, R.choice(["ops planning", "team scheduling", "vendor tools", "", ""]) if src == "google" else ""]
        later = ["google", "organic", "", "", ""] if on_member and R.random() < 0.15 else utm      # contact came back another way
        team, rep = R.choice(SEG_TEAM[seg]), ""
        if seg != "SELF" and R.random() < 0.15:
            team, rep = "", (SEG_REP[seg] if R.random() < 0.5 else "rep-109")
        ctype = ctype if R.random() < 0.86 else R.choice(["Live Chat", "Demo Request", "Guide Download", "Other"])
        m = {"id": "MEM%05d" % (len(members) + 1), "created_date": stamp(created or d),
             "responded_date": "" if R.random() < 0.07 and not created else d.isoformat(),
             "contact_id": contact, "account_id": acct, "campaign_name": camp.replace("_", " ").title(), "campaign_type": ctype,
             "routed_team": team, "routed_rep": rep}
        for k, v, c in zip(("source", "medium", "campaign", "content", "term"), utm, later):
            m["utm_" + k], m["contact_utm_" + k] = (v if on_member else ""), c
        members.append(m)
        touched.append({"seg": seg, "acct": acct, "contact": contact, "date": d, "ctype": ctype})

    for plat, camp, ctype, _, mix, fmts, per_day, cpl, lo, hi in CAMPAIGNS:
        if not mix:
            continue
        d = lo
        while d <= hi:
            for _ in range(poisson(per_day * 0.87 / cpl)):
                seg, f = pick(mix), R.choices(fmts, [0.62, 0.38][:len(fmts)] if len(fmts) > 1 else [1])[0]
                content = "leadgen-form" if f == "Lead Gen Form" else (creative[(camp, f)] if R.random() < 0.7 else "")
                add_member(d, *UTM[plat], camp, ctype, seg, content)
            d += timedelta(days=1)
    for src, med, camp, ctype, mix in OTHER_PAID:
        for _ in range(46):
            add_member(START + timedelta(days=R.randrange((END - START).days)), src, med, camp, ctype, pick(mix), "")
    for _ in range(30):                                                  # not paid: must be dropped
        add_member(START + timedelta(days=R.randrange((END - START).days)), "partner-blog", "referral", "na_cm_referral", "Other", "COM", "")
    form_fills = list(touched)
    for _ in range(11):                                                  # reached the CRM after Q1 2025 was locked
        add_member(date(2025, 3, R.randrange(18, 31)), "linkedin", "paid-social", "na_cm_guide_mofu_benchmark", "Guide Download",
                   "COM", "leadgen-form", created=date(2025, 4, R.randrange(14, 28)))
    signals = []
    for _ in range(74):                                                  # workflow signals, no form fill
        acct = R.choice(pool[R.choice(["COM", "ENT"])]) if R.random() < 0.45 else new_account(R.choice(["COM", "ENT"]))
        d = START + timedelta(days=R.randrange((END - START).days))
        add_member(d, "signal-workflow", "paid-signal", "intent_surge_accounts", "Other", "ENT", "", acct=acct)
        signals.append((acct, d))

    # ---- opportunities ----
    seg_of_acct = {a: s for s, ids in pool.items() for a in ids}
    name_of = {a["id"]: a["name"] for a in accounts}
    opps, roles, won, used = [], [], [], set()

    def add_opp(acct, created, primary, name=None):
        seg = seg_of_acct[acct]
        i = "OPP%05d" % (len(opps) + 1)
        budget = R.lognormvariate(math.log(6100 if seg == "ENT" else 2150), 0.42)
        outcome = R.choices(["Closed Won", "Closed Lost", ""], [0.27, 0.45, 0.28])[0]
        close = created + timedelta(days=R.randrange(18, 105)) if outcome else None
        contracted = R.random() < 0.6
        start = (close or created) + timedelta(days=5)
        opps.append({"id": i, "name": name or name_of[acct] + " - New Business", "account_id": acct,
                     "record_type": "New Business - " + ("Enterprise" if seg == "ENT" else "Commercial"),
                     "created_date": stamp(created), "close_date": close.isoformat() if close else "",
                     "stage": outcome or R.choice(["Discovery", "Evaluation", "Proposal"]),
                     "total_amount": "%.0f" % (budget * 12), "monthly_budget": "%.0f" % budget if contracted else "",
                     "contract_start": start.isoformat(), "contract_end": (start + timedelta(days=365)).isoformat()})
        roles.append({"opportunity_id": i, "contact_id": primary, "is_primary": "true"})
        if outcome == "Closed Won" and close <= END:
            won.append((acct, close, budget))

    for t in sorted(form_fills, key=lambda t: (t["date"], t["contact"])):
        if t["seg"] == "SELF" or t["acct"] in used:
            continue
        p = {"Demo Request": .34, "Demo Form": .34, "Live Chat": .24, "Trial Signup": .16}.get(t["ctype"], .13)
        if R.random() < p:
            created = t["date"] + timedelta(days=min(R.choice([1, 3, 6, 12, 20, 34, 55, 81, 90, 97]), 97))
            if created <= END:
                used.add(t["acct"])
                add_opp(t["acct"], created, t["contact"] if R.random() < 0.64 else new_contact(t["acct"]))
    for acct, d in signals:
        if acct not in used and R.random() < 0.5 and d + timedelta(days=40) <= END:
            used.add(acct)
            add_opp(acct, d + timedelta(days=R.randrange(5, 40)), new_contact(acct))
    for _ in range(38):                                                  # outbound, no paid touch: must not be credited
        acct = new_account(R.choice(["COM", "ENT"]))
        seg_of_acct[acct] = "ENT" if acct in pool["ENT"] else "COM"
        name_of[acct] = accounts[-1]["name"]
        add_opp(acct, START + timedelta(days=R.randrange((END - START).days)), new_contact(acct))
    for n in range(4):                                                   # test records: must be dropped
        t = R.choice([t for t in form_fills if t["seg"] != "SELF"])
        if t["date"] + timedelta(days=5) <= END:
            add_opp(t["acct"], t["date"] + timedelta(days=5), t["contact"], name="Test - please ignore %d" % (n + 1))

    # ---- revenue ----
    revenue = []

    def pay(acct, first, monthly, churn, gap=None, first_label=None):
        m, v = first.replace(day=1), monthly
        while m <= END:
            quiet = gap and gap[0] <= m < gap[1]
            if not quiet:
                part = 1 - (first.day - 1) / 30 if m == first.replace(day=1) else 1
                revenue.append([acct, "%04d-%02d" % (m.year, m.month), "%.2f" % max(0, v * part * R.uniform(0.9, 1.12)),
                                (first_label or first).isoformat()])
                if m > first and R.random() < churn:
                    break
                v *= R.uniform(0.98, 1.035)
            m = (m.replace(day=28) + timedelta(days=5)).replace(day=1)

    paying = set()
    for acct, close, budget in won:
        if acct not in paying:
            paying.add(acct)
            pay(acct, close + timedelta(days=R.randrange(3, 24)), budget * R.uniform(.8, 1.1), .045 if seg_of_acct[acct] == "COM" else .02)
    for t in form_fills:                                                 # self-serve: signs up alone after the form fill
        if t["seg"] == "SELF" and t["acct"] not in paying and R.random() < 0.31:
            paying.add(t["acct"])
            pay(t["acct"], t["date"] + timedelta(days=R.choice([0, 0, 1, 2, 5, 14, 33, 88])), R.lognormvariate(math.log(195), .5), .10)
    for t in R.sample([t for t in form_fills if t["seg"] == "COM" and t["acct"] not in used and t["acct"] not in paying
                       and date(2024, 7, 1) < t["date"] < date(2025, 3, 1)], 5):   # old customers who left and came back
        paying.add(t["acct"])
        back = t["date"] + timedelta(days=45)
        add_opp(t["acct"], t["date"] + timedelta(days=9), t["contact"])
        pay(t["acct"], date(2023, 2, 10), 1700, 0, gap=(date(2023, 9, 1), back.replace(day=1)))

    # ---- CRM edits made after Q1 2025 was locked ----
    edits = []
    for m in R.sample([m for m in members if "2025-01-01" <= m["responded_date"] <= "2025-05-05"], 34):
        f, v = R.choice([("routed_team", "Enterprise Sales"), ("routed_team", ""), ("utm_campaign", "renamed_campaign"), ("campaign_type", "Other")])
        edits.append({"member_id": m["id"], "edited_on": (date(2025, 4, 14) + timedelta(days=R.randrange(28))).isoformat(), "field": f, "value": v})

    def write(name, rows, cols=None):
        with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols or list(rows[0]))
            w.writerows(rows if cols else [list(r.values()) for r in rows])

    os.makedirs(OUT, exist_ok=True)
    write("ad_spend.csv", spend, ["date", "platform", "campaign", "landing_offer", "ad_format", "spend"])
    write("campaign_members.csv", members)
    write("crm_edits.csv", sorted(edits, key=lambda e: (e["edited_on"], e["member_id"])))
    write("accounts.csv", accounts)
    write("opportunities.csv", opps)
    write("contact_roles.csv", roles)
    write("revenue_monthly.csv", sorted(revenue), ["account_id", "month", "revenue", "first_spend_date"])
    with open(os.path.join(OUT, "ad_formats.json"), "w") as f:
        json.dump(ad_ids, f, indent=1)
    print("  sample data: %d members, %d opportunities, %d paying accounts, $%s ad spend" % (
        len(members), len(opps), len({r[0] for r in revenue}), format(round(sum(float(r[5]) for r in spend)), ",")))


if __name__ == "__main__":
    main()
