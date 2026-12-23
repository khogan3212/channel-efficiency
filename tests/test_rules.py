"""Attribution, routing, spend splits: the rules on their own, no files."""
import ast
import os
import pathlib
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import apply_method_c
import attribution as A
import build_monthly_spend
import cm_convspend
import cm_finance_forward
import config
import money
from build_dashboard import md_to_html, render
from funnel_stage import stage_of

OPP = date(2025, 5, 1)


def touch(days_before, contact="C1", workflow=False, id="M1", **kw):
    return dict({"id": id, "date": OPP - timedelta(days=days_before), "contact": contact, "workflow": workflow,
                 "ch": "Meta Ads", "fmt": "Video"}, **kw)


class Tie(unittest.TestCase):
    def tier(self, *touches, primary=("C1",)):
        tied = A.tie_opp(list(touches), OPP, set(primary))
        return tied and tied[0]

    def test_window_includes_both_ends(self):
        for days, expected in ((0, "primary"), (90, "primary"), (91, None), (-1, None)):
            self.assertEqual(self.tier(touch(days)), expected, "%d days before" % days)

    def test_tiers(self):
        self.assertEqual(self.tier(touch(5)), "primary")
        self.assertEqual(self.tier(touch(5, contact="C2")), "account-only")
        self.assertEqual(self.tier(touch(5, workflow=True)), "influenced")
        self.assertIsNone(self.tier())

    def test_the_primary_contacts_signal_is_still_only_influence(self):
        self.assertEqual(self.tier(touch(5, contact="C2"), touch(2, workflow=True, id="M2")), "account-only")

    def test_a_form_fill_beats_a_newer_signal(self):
        tier, t = A.tie_opp([touch(60, id="form"), touch(1, workflow=True, id="signal")], OPP, {"C1"})
        self.assertEqual((tier, t["id"]), ("primary", "form"))

    def test_an_expired_primary_touch_does_not_lift_the_tier(self):
        self.assertEqual(self.tier(touch(91), touch(10, contact="C2", id="M2")), "account-only")

    def test_newest_touch_wins_and_row_order_does_not_matter(self):
        ts = [touch(9, id="a"), touch(3, id="b"), touch(3, id="c")]
        self.assertEqual(A.tie_opp(ts, OPP, {"C1"})[1]["id"], "c")
        self.assertEqual(A.tie_opp(ts[::-1], OPP, {"C1"})[1]["id"], "c")

    def test_a_primary_credit_goes_to_the_primary_contacts_own_touch(self):
        own, other = touch(40, id="own", ch="Paid Search"), touch(2, contact="C2", id="colleague")
        tier, t = A.tie_opp([own, touch(60, id="older"), other], OPP, {"C1"})
        self.assertEqual((tier, t["id"]), ("primary", "own"))
        self.assertEqual(A.tie_opp([own, other], OPP, {"C9"})[1]["id"], "colleague")          # account-only: the latest of all

    def test_unknown_format_is_borrowed_from_the_same_channel_only(self):
        t = touch(3, fmt="Unknown")
        self.assertEqual(A.tie_format(t, [t, touch(9, fmt="Carousel")], OPP), "Carousel")
        self.assertEqual(A.tie_format(t, [t, touch(9, ch="LinkedIn Ads"), touch(95)], OPP), "Unknown")


class Fields(unittest.TestCase):
    def test_test_records_match_whole_words(self):
        self.assertTrue(A.is_test_record("Test - please ignore"))
        for name in ("Contest Labs", "Latest Dental", "Attestation Co"):
            self.assertFalse(A.is_test_record(name), name)

    def test_utc_timestamps_become_local_dates(self):
        self.assertEqual(A.local_date("2025-04-01T03:30:00Z"), date(2025, 3, 31))      # still March in Chicago
        self.assertEqual(A.local_date("2025-04-01"), date(2025, 4, 1))

    def test_channels(self):
        for src, med, ch in (("google", "cpc", "Paid Search"), ("google", "organic", None), ("facebook", "referral", None),
                             ("LinkedIn", "paid-social", "LinkedIn Ads"), ("newsletter", "sponsored-email", "Other Paid"),
                             ("", "", None), ("null", "undefined", None), ("partner-site", "", None)):
            self.assertEqual(A.channel_of(src, med), ch, (src, med))

    def test_unpaid_mediums_never_count_whatever_the_source(self):
        for src in ("linkedin", "facebook", "instagram", "reddit", "youtube", "google"):
            for med in ("social", "organic-social", "organic_social", "email", "newsletter", "referral", "non-paid", ""):
                self.assertIsNone(A.channel_of(src, med), (src, med))

    def test_paid_mediums_in_any_spelling(self):
        for src, med, ch in (("linkedin", "paid_social", "LinkedIn Ads"), ("facebook", "PaidSocial", "Meta Ads"), ("instagram", "cpc", "Meta Ads"),
                             ("google-ads", "pmax", "Paid Search"), ("bing", "cpc", "Paid Search"), ("reddit", "paid-social", "Other Paid"),
                             ("signal-workflow", "paid-signal", "Programmatic")):
            self.assertEqual(A.channel_of(src, med), ch, (src, med))

    def test_every_channel_has_a_default_segment(self):
        self.assertEqual(set(config.CHANNEL_DEFAULT_SEGMENT), set(config.CHANNELS))

    def test_routing(self):
        self.assertEqual(A.route_segment("Enterprise Sales", "rep-101", "M1"), "ENT")       # the team beats the rep
        self.assertEqual(A.route_segment("", "rep-101", "M1"), "COM")
        self.assertEqual(A.route_segment("", "", "M1"), "SELF")
        split = [A.route_segment("", "rep-109", "M%d" % i) for i in range(4000)]
        self.assertAlmostEqual(split.count("COM") / 4000, config.REP_SEGMENT["rep-109"]["COM"], delta=0.03)

    def test_monthly_value(self):
        self.assertEqual(A.monthly_value("12000", "900", "", ""), 900)
        self.assertEqual(A.monthly_value("12000", "", "2025-01-01", "2025-07-01"), 2000)
        self.assertEqual(A.monthly_value("12000", "", "", ""), 1000)
        self.assertEqual(A.monthly_value("", "", "", ""), 0)

    def test_stage_reads_whole_tokens(self):
        self.assertEqual(stage_of("na_cm_demo_mofu_x", "Demo Request"), "MOFU")
        self.assertEqual(stage_of("plain name", "Webinar"), "MOFU")
        self.assertIsNone(stage_of("plain name", "Other"))


def spend(camp, amount, cp="Guide", fmt="Video", ch="Meta Ads", q="Q1 2025", month="2025-02"):
    return {"ch": ch, "camp": camp, "cp": cp, "fmt": fmt, "q": q, "month": month, "spend": amount}


def lead(camp, seg, cp, n, ch="Meta Ads", q="Q1 2025"):
    return {"ch": ch, "camp": camp, "seg": seg, "cp": cp, "q": q, "leads": n}


class Spend(unittest.TestCase):
    def test_split_keeps_every_cent(self):
        self.assertEqual(money.split(100, {"a": 1, "b": 1, "c": 1}), {"a": 33.34, "b": 33.33, "c": 33.33})
        for amount in (0.01, 0.05, 99.99, 1234.57):
            self.assertEqual(round(sum(money.split(amount, {"a": 3, "b": 7, "c": 11, "d": 0}).values()), 2), amount)

    def test_a_credit_is_split_like_a_charge(self):
        for amount in (-0.01, -100, -1234.57):
            parts = money.split(amount, {"a": 3, "b": 7, "c": 11})
            self.assertEqual(round(sum(parts.values()), 2), amount)
            self.assertEqual(parts, {k: -v for k, v in money.split(-amount, {"a": 3, "b": 7, "c": 11}).items()})

    def test_method_c_carries_a_credit_with_and_without_leads(self):
        rows = [dict(spend("a", -30), seg="COM"), dict(spend("c", -7, ch="Programmatic"), seg="COM"),
                dict(spend("c", 9, cp="Other", ch="Programmatic"), seg="COM")]
        out, _ = apply_method_c.redistribute(rows, [lead("a", "COM", "Webinar", 2), lead("a", "COM", "Guide", 1)])
        self.assertEqual({(r["camp"], r["cp"]): r["spend"] for r in out},
                         {("a", "Webinar"): -20, ("a", "Guide"): -10, ("c", "Guide"): -7, ("c", "Other"): 9})

    def test_stage_shares_survive_a_credit_that_almost_cancels_the_quarter(self):
        month = [{"seg": "COM", "ch": "Meta Ads", "camp": "plain", "month": "2025-02", "spend": 100}]
        detail = [dict(spend("plain", 100, cp="Guide"), seg="COM"), dict(spend("plain", -99, cp="Demo Request"), seg="COM")]
        share = build_monthly_spend.shares(month, detail, ("seg", "month"))["COM"]["2025-02"]
        self.assertTrue(all(0 <= v <= 1 for v in share.values()), share)

    def test_spend_follows_the_campaigns_leads(self):
        mix = cm_convspend.lead_mix([lead("Camp X", "COM", "Guide", 3), lead("camp x", "SELF", "Guide", 1)])
        self.assertEqual(money.split(400, cm_convspend.seg_split(mix, "Meta Ads", "CAMP X", "Q1 2025")), {"COM": 300, "SELF": 100})

    def test_zero_lead_campaign_falls_back_to_name_then_channel(self):
        seg = lambda ch, camp: list(cm_convspend.seg_split({}, ch, camp, "Q1 2025"))[0]
        self.assertEqual(seg("Meta Ads", "na_en_launch"), "ENT")                    # token in the name
        self.assertEqual(seg("Paid Search", "Legacy Search - Category"), "COM")     # hand map
        self.assertEqual(seg("Meta Ads", "Spring trial push"), "SELF")              # keyword
        self.assertEqual(seg("LinkedIn Ads", "Something else"), "ENT")              # channel default

    def test_leads_of_another_quarter_do_not_split_this_one(self):
        mix = cm_convspend.lead_mix([lead("na_en_launch", "COM", "Guide", 5, q="Q4 2024")])
        self.assertEqual(cm_convspend.seg_split(mix, "Meta Ads", "na_en_launch", "Q1 2025"), {"ENT": 1})

    def test_method_c_tiers(self):
        rows = [dict(spend("a", 100.01), seg="COM"), dict(spend("b", 50), seg="COM"), dict(spend("c", 10, ch="Programmatic"), seg="COM")]
        leads = [lead("a", "COM", "Webinar", 2), lead("a", "COM", "Live Chat", 1)]
        out, tiers = apply_method_c.redistribute(rows, leads)
        self.assertEqual(tiers, {1: 100.01, 2: 50, 3: 10})
        by = {(r["camp"], r["cp"]): r["spend"] for r in out}
        self.assertEqual(by[("a", "Webinar")], 66.67)
        self.assertEqual(by[("a", "Live Chat")], 33.34)
        self.assertEqual(by[("c", "Guide")], 10)                                   # no leads anywhere: landing page kept

    def test_method_c_keeps_segment_and_format_totals(self):
        rows = [dict(spend("a", x, fmt=f, cp=c), seg=s) for x, f, c, s in (
            (10.01, "Video", "Guide", "COM"), (7.77, "Video", "Other", "COM"), (3.33, "Carousel", "Guide", "SELF"))]
        out, _ = apply_method_c.redistribute(rows, [lead("a", "COM", c, 1) for c in ("Webinar", "Guide", "Live Chat")])
        for keys in (("seg",), ("fmt",), ("seg", "fmt", "q")):
            self.assertEqual(cm_convspend.nest(rows, keys), cm_convspend.nest(out, keys))
        self.assertEqual(apply_method_c.redistribute(out, [lead("a", "COM", c, 1) for c in ("Webinar", "Guide", "Live Chat")])[0], out)

    def test_monthly_stage_shares_leave_unmapped_spend_out(self):
        month = [{"seg": "COM", "ch": "Meta Ads", "camp": "plain", "month": "2025-02", "spend": 80}]
        detail = [dict(spend("plain", 60, cp="Guide"), seg="COM"), dict(spend("plain", 20, cp="Other"), seg="COM")]
        self.assertEqual(build_monthly_spend.shares(month, detail, ("seg", "month")),
                         {"COM": {"2025-02": {"TOFU": 0, "MOFU": 0.75, "BOFU": 0}}})


class Customers(unittest.TestCase):
    def test_self_serve_credit_goes_to_the_earliest_form_fill(self):
        ts = [dict(touch(d, id="M%d" % d, ch=ch), acct="NEW", cp="Guide", camp="c", src="s", med="m")
              for d, ch in ((95, "Programmatic"), (60, "Paid Search"), (5, "Meta Ads"))]
        got = cm_finance_forward.classify(date(2025, 1, 1), OPP, OPP, ts, {}, {"NEW": OPP}, {})
        self.assertEqual((got["NEW"]["ch"], got["NEW"]["match"]), ("Paid Search", "self-serve"))        # day 95 is outside the window


class Code(unittest.TestCase):
    def test_no_unused_imports(self):
        for path in sorted(pathlib.Path(A.__file__).parent.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            names = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
            self.assertEqual(names - {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}, set(), path.name)


class Page(unittest.TestCase):
    TEMPLATE = "<script>\n  var A = null;  // @data\n</script><!--METHODOLOGY_HTML-->"

    def test_data_cannot_close_the_script(self):
        page = render(self.TEMPLATE, {"A": "</script><b>"}, "")
        self.assertEqual(page.count("</script>"), 1)

    def test_a_drifted_template_fails(self):
        with self.assertRaises(SystemExit):
            render(self.TEMPLATE, {"B": 1}, "")
        with self.assertRaises(SystemExit):
            render(self.TEMPLATE, {}, "")

    def test_markdown_is_escaped(self):
        self.assertEqual(md_to_html("a <b> **c**"), "<p>a &lt;b&gt; <strong>c</strong></p>")


if __name__ == "__main__":
    unittest.main()
