"""The whole pipeline on the sample data, in a temp folder: the freeze and the lock hold, a second run gives the same
bytes, and the reconciliation passes and can fail."""
import copy
import csv
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODE)
import reconcile
import weekly_check

STEPS = [["load_spend.py"], ["cm_etl_forward.py"], ["cm_convspend.py"], ["cm_finance_forward.py"], ["merge_dashboard_data.py"],
         ["apply_method_c.py"], ["build_monthly_spend.py"], ["build_dashboard.py"], ["reconcile.py"]]


class Home:
    """one pipeline home with its own copy of the sample data"""

    def __init__(self, root, name, data=None):
        self.dir = os.path.join(root, name)
        self.src = os.path.join(self.dir, "source")
        shutil.copytree(data or os.path.join(CODE, "sample_data"), self.src)

    def run(self, *cmd, today="2025-04-11", ok=True):
        env = dict(os.environ, CHANNEL_EFF_HOME=self.dir, CHANNEL_EFF_SOURCE=self.src, CHANNEL_EFF_TODAY=today, PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run([sys.executable, os.path.join(CODE, cmd[0])] + list(cmd[1:]), env=env, capture_output=True, text=True)
        if ok and p.returncode:
            raise AssertionError("%s failed:\n%s%s" % (cmd[0], p.stdout, p.stderr))
        return p

    def build(self, cutoff, today):
        for step in [["data_window.py", "set", cutoff]] + STEPS:
            self.run(*step, today=today)

    @property
    def page(self):
        return os.path.join(self.dir, "channel-efficiency-dashboard.html")

    def data(self):
        return reconcile.page_data(self.page)

    def edit(self, name, change):
        """rewrite one source file; change(row) returns the row, a list of rows, or None to drop it"""
        path = os.path.join(self.src, name)
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
        cols, out = list(rows[0]), []
        for r in rows:
            r = change(r)
            out += r if isinstance(r, list) else [r] if r else []
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, cols, lineterminator="\n")
            w.writeheader()
            w.writerows(out)
        return len(out)

    def hashes(self):
        out = {}
        for folder, _, files in os.walk(self.dir):
            for n in files:
                p = os.path.join(folder, n)
                with open(p, "rb") as f:
                    out[os.path.relpath(p, self.dir)] = hashlib.sha256(f.read()).hexdigest()
        return out


def facts(data, quarter):
    """spend, leads and their rows for one quarter: what a lock must hold still"""
    cells = {(s, c): (v["spend"], v["leads"]) for s, qs in data["REAL_DATA"].items() for c, v in qs[quarter].items()}
    rows = [[r for r in data[k] if r["q"] == quarter] for k in ("SPEND_DETAIL", "LEAD_DETAIL")]
    return cells, rows


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.home = h = Home(cls.tmp.name, "main")
        h.run("freeze_history.py", "2024-12-31", "--as-of", "2025-03-31")
        h.build("2025-04-10", "2025-04-11")
        cls.april = h.data()
        cls.early = h.run("lock_quarter.py", "Q1 2025", today="2025-04-09", ok=False)
        cls.wrong = h.run("lock_quarter.py", "Q2 2025", ok=False)
        h.run("lock_quarter.py", "Q1 2025")
        h.build("2025-04-10", "2025-04-11")
        cls.locked = h.data()
        h.build("2025-05-18", "2025-05-19")
        cls.may, cls.hashes = h.data(), h.hashes()

    def branch(self, name):
        """a copy of the finished home, to change its sources"""
        h = Home.__new__(Home)
        h.dir = os.path.join(self.tmp.name, name)
        h.src = os.path.join(h.dir, "source")
        shutil.copytree(self.home.dir, h.dir)
        return h

    def test_second_run_is_identical(self):
        h = self.branch("again")
        h.build("2025-05-18", "2025-05-19")
        self.assertEqual(h.hashes(), self.hashes)

    def test_sample_data_is_reproducible(self):
        def read():
            return {p.name: p.read_bytes() for p in pathlib.Path(CODE, "sample_data").iterdir()}
        before = read()
        subprocess.run([sys.executable, os.path.join(CODE, "make_sample_data.py")], check=True, capture_output=True,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        after = read()
        self.assertEqual(before, after)

    def test_locking_changes_no_number(self):
        self.assertEqual(self.april, self.locked)

    def test_lock_waits_and_goes_in_order(self):
        self.assertNotEqual(self.early.returncode, 0)
        self.assertIn("it can be locked from 2025-04-10", self.early.stderr)
        self.assertNotEqual(self.wrong.returncode, 0)

    def test_locked_quarter_survives_changed_sources(self):
        h = self.branch("changed")
        in_q1 = lambda d: "2025-01-01" <= d[:10] <= "2025-03-31"
        first = {"done": False}

        def crm(r):
            if not in_q1(r["responded_date"] or r["created_date"]):
                return r
            if not first["done"]:                                   # one lead arrives late, with a date in the locked quarter
                first["done"] = True
                return [r, dict(r, id="MEM99999")]
            if r["id"][-1] == "3":                                  # some are deleted
                return None
            if r["id"][-1] == "5":                                  # some are re-routed and re-tagged
                return dict(r, routed_team="Enterprise Sales", utm_campaign="renamed")
            return r
        h.edit("campaign_members.csv", crm)
        h.edit("ad_spend.csv", lambda r: dict(r, spend="%.2f" % (float(r["spend"]) * 3)) if r["date"] < "2025-04-01" else r)
        h.build("2025-05-18", "2025-05-19")
        now = h.data()
        for q in ("Q2 2024", "Q3 2024", "Q4 2024", "Q1 2025"):
            self.assertEqual(facts(now, q), facts(self.may, q), q)
        self.assertEqual(weekly_check.changed(self.may["REAL_DATA"], now["REAL_DATA"], ["Q1 2025"]), [])

    def test_leads_are_fetched_by_response_date(self):
        """Somebody added to a campaign long ago who responds now is a lead now, before and after the quarter is locked."""
        h = Home(self.tmp.name, "early-members")
        moved = set()

        def added_long_ago(r):
            if "2025-01-01" <= r["responded_date"] <= "2025-03-31" and r["created_date"] < "2025-04-10" and r["id"][-1] in "27":
                moved.add(r["id"])
                return dict(r, created_date="2024-06-03T15:00:00Z")
            return r
        h.edit("campaign_members.csv", added_long_ago)
        self.assertGreater(len(moved), 40)
        h.run("freeze_history.py", "2024-12-31", "--as-of", "2025-03-31")
        h.build("2025-04-10", "2025-04-11")
        self.assertEqual(facts(h.data(), "Q1 2025"), facts(self.april, "Q1 2025"))
        h.run("lock_quarter.py", "Q1 2025")
        h.edit("campaign_members.csv", lambda r: None if r["id"] in moved else r)          # and then deleted in the CRM
        h.build("2025-05-18", "2025-05-19")
        self.assertEqual(facts(h.data(), "Q1 2025"), facts(self.may, "Q1 2025"))

    def test_a_platform_credit_lowers_spend(self):
        h = self.branch("credit")
        credit = ["2025-05-05", "programmatic", "na_en_awareness_tofu_accounts", "", "Display", "-5000.00"]
        path = os.path.join(h.src, "ad_spend.csv")
        with open(path, "a") as f:
            f.write(",".join(credit) + "\n")
        h.build("2025-05-18", "2025-05-19")                                                # reconcile.py runs inside
        spend = lambda d, q: round(sum(c["spend"] for qs in d["REAL_DATA"].values() for c in qs[q].values()), 2)
        self.assertEqual(round(spend(self.may, "Q2 2025") - spend(h.data(), "Q2 2025"), 2), 5000)
        self.assertEqual(spend(self.may, "Q1 2025"), spend(h.data(), "Q1 2025"))

    def test_reconcile_adds_up_the_raw_sources_itself(self):
        """The page is left alone and the sources change under it: only a check against the raw rows can notice."""
        def spend(r):
            return dict(r, spend="%.2f" % (float(r["spend"]) + 1)) if r["date"] == "2025-05-02" and r["platform"] == "meta" else r

        def lead(r):
            return [r, dict(r, id=r["id"] + "x")] if r["responded_date"] == "2025-05-02" else r

        def paid(r):
            return dict(r, revenue="%.2f" % (float(r["revenue"]) + 50)) if r["month"] == "2025-04" else r
        h = self.branch("raw")
        for file, change in (("ad_spend.csv", spend), ("campaign_members.csv", lead), ("revenue_monthly.csv", paid)):
            h.edit(file, change)
        p = h.run("reconcile.py", today="2025-05-19", ok=False)
        self.assertEqual(p.returncode, 1)
        for name in ("spend", "leads", "revenue"):
            self.assertIn("MISMATCH " + name, p.stdout)

    def test_the_sample_page_is_the_current_build(self):
        with open(self.home.page, encoding="utf-8") as f:
            page = f.read().replace("var IS_SAMPLE = false;", "var IS_SAMPLE = true;")     # this home reads a copy of the data
        with open(os.path.join(CODE, "sample-dashboard.html"), encoding="utf-8") as f:
            self.assertTrue(page == f.read(), "run ./run_demo.sh and copy demo/channel-efficiency-dashboard.html to sample-dashboard.html")

    def test_an_open_quarter_does_follow_its_sources(self):
        h = self.branch("open")
        h.edit("ad_spend.csv", lambda r: dict(r, spend="%.2f" % (float(r["spend"]) * 3)) if r["date"] >= "2025-04-01" else r)
        h.build("2025-05-18", "2025-05-19")
        now = h.data()
        self.assertTrue(weekly_check.changed(self.may["REAL_DATA"], now["REAL_DATA"], ["Q2 2025"]))
        self.assertEqual(facts(now, "Q1 2025"), facts(self.may, "Q1 2025"))

    def test_outcomes_keep_moving_after_the_lock(self):
        won = lambda d: sum(c["wins"] for qs in d["REAL_DATA"].values() for c in qs["Q1 2025"].values())
        self.assertGreater(won(self.may), won(self.april))

    def test_weekly_check_fails_when_a_closed_quarter_moves(self):
        moved = copy.deepcopy(self.may["REAL_DATA"])
        moved["COM"]["Q1 2025"]["Meta Ads"]["leads"] += 1
        self.assertEqual(len(weekly_check.changed(self.may["REAL_DATA"], moved, ["Q1 2025"])), 1)

    def test_no_test_records_and_no_uncredited_accounts(self):
        names = [o["n"] for o in self.may["OPP_DETAIL"]]
        self.assertFalse([n for n in names if n.startswith("Test -")])
        self.assertTrue([n for n in names if "Contest" in n or "Latest" in n])

    def test_reconcile_catches_a_break(self):
        build = lambda path: reconcile.paths.jload(path.replace(reconcile.paths.BUILD, os.path.join(self.home.dir, "build")))
        good = reconcile.check(self.may, build)
        self.assertEqual(good.bad, [])
        self.assertGreater(good.count, 1000)
        breaks = {
            "spend": lambda d: d["SPEND_DETAIL"][0].update(spend=d["SPEND_DETAIL"][0]["spend"] + 0.01),
            "leads": lambda d: d["LEAD_DETAIL"].pop(),
            "opps": lambda d: d["OPP_DETAIL"][0].update(match="influenced" if d["OPP_DETAIL"][0]["match"] != "influenced" else "primary"),
            "revenue": lambda d: next(r for r in d["REV_DETAIL"] if r["rm"])["rm"].update({"2025-04": 1}),
            "a new segment": lambda d: d["LEAD_DETAIL"][0].update(seg="NEW"),
        }
        for name, do in breaks.items():
            bad = copy.deepcopy(self.may)
            do(bad)
            self.assertTrue(reconcile.check(bad, build).bad, name)


if __name__ == "__main__":
    unittest.main()
