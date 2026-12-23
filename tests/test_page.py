"""The dashboard's own arithmetic, in a real browser: sample-dashboard.html is opened in headless Chrome, clicked through,
and what it shows is compared with figures worked out here from the page's data. Skipped where Chrome is not installed."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

CODE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, CODE)
import config
import reconcile
from data_window import q_of_month

CHROME = next((p for p in [os.environ.get("CHROME", "")] + [shutil.which(n) or "" for n in ("google-chrome", "chromium", "chrome")] +
               ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"] if p and os.path.exists(p)), None)

# runs in the page after its own script; every step clicks what a person would click
PROBE = r"""<script>
(function(){
  var out={errors:window.__errors||[]};
  function $(s){ return document.querySelector(s); }
  function all(s){ return [].slice.call(document.querySelectorAll(s)); }
  function txt(e){ return e.textContent.replace(/ⓘ/g,"").trim(); }
  function kpi(name){ return all("#kpiRow .kpi").filter(function(k){ return txt(k.querySelector(".k-label")).indexOf(name)===0; })[0].title; }
  function table(s){ return all(s+" tr").map(function(r){ return [].map.call(r.cells,txt); }); }
  function months(){ return table("#trendChart .vz-tv table"); }
  function look(){ return { spend:kpi("Total spend"), cac:kpi(LINE==="SELF"?"Cost / customer":"Blended CAC"), tiles:all("#mf-tiles .tile").map(txt),
    fitHead:all("#mf-fit-head th").map(txt), fit:table("#mf-fit"), rankHead:all("#rankHead th").map(txt), months:months() }; }
  var LINE="ALL";
  function line(l){ LINE=l; $('[data-line="'+l+'"]').click(); }
  function period(p){ $('#qtrPop [data-preset="'+p+'"]').click(); }
  function tab(t){ $('#sideNav [data-tab="'+t+'"]').click(); }
  function edit(values){ $("#editBtn").click(); for(var ch in values) $('.cell-in[data-key="'+ch+'"][data-field="spend"]').value=values[ch];
    out.editText=txt($("#modalBody")); all("#modalFoot button").pop().click(); }
  try{
    period("this");  out.all=look();
    line("SELF");    out.self=look();
    line("COM");     out.com=look();
    edit({"Paid Search":100000,"Meta Ads":-500}); out.edited=look();
    all("#stageChecks input").filter(function(i){ return i.value==="BOFU"; })[0].click(); out.editedBofu=look();
    $('#stagePop [data-preset="all"]').click();
    tab("stageoffer"); out.cpl=table("#so-leads"); tab("efficiency");
    $("#resetBtn").click(); all("#modalFoot button").pop().click(); out.restored=look();
    out.csvBefore=table("#rankBody"); $("#importBtn").click();
    $("#csvIn").value="COM,__Q__,Paid Search,4000,,,,,\nCOM,__Q__,Meta Ads,,,,,,\nCOM,__Q__,LinkedIn Ads,,0,,,,";
    all("#modalFoot button").pop().click(); out.csvToast=txt($("#toast")); out.csvAfter=table("#rankBody"); out.kpiText=txt($("#kpiRow"));
    $("#resetBtn").click(); all("#modalFoot button").pop().click();
    tab("scorecard"); var s=$('#sc-spendBody select.segsel'); out.movedFrom=s.value; out.movedAmount=txt(s.closest("tr").lastElementChild);
    s.value="SELF"; s.dispatchEvent(new Event("change",{bubbles:true})); tab("efficiency"); out.moved=look();
  }catch(e){ out.errors.push(String(e.stack||e)); }
  var pre=document.createElement("script"); pre.type="application/json"; pre.id="probe"; pre.textContent=JSON.stringify(out).replace(/</g,"\\u003c"); document.body.appendChild(pre);
})();
</script>"""


def dollars(text):
    return float(re.sub(r"[^\d.\-]", "", text.replace("−", "-")))


@unittest.skipUnless(CHROME, "Chrome is not installed")
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sample = os.path.join(CODE, "sample-dashboard.html")
        cls.data = reconcile.page_data(sample)
        page = pathlib.Path(sample).read_text(encoding="utf-8")
        page = page.replace("<script>\n", '<script>window.__errors=[]; window.onerror=function(m){ window.__errors.push(m); };</script>\n<script>\n', 1)
        page = page.replace("</body>", PROBE.replace("__Q__", cls.data["QUARTERS"][-1]) + "</body>")
        tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, tmp, ignore_errors=True)
        file = pathlib.Path(tmp, "page.html")
        file.write_text(page, encoding="utf-8")
        found = cls.dump(file, tmp)
        if not found:
            raise AssertionError("the page did not run in " + CHROME)
        cls.seen = json.loads(found[1])
        # the last quarter, worked out from the page's data: spend by month, and customers with their credit
        d = cls.data
        cls.q = d["QUARTERS"][-1]
        cls.booked = max(m for r in d["REV_DETAIL"] for m in r["rm"])
        cls.months = [m for m in d["MONTHS"] if q_of_month(m) == cls.q]

    @staticmethod
    def dump(file, tmp):
        """The page as Chrome holds it after its scripts ran. Chrome can print it and then not exit, so read a file and stop it."""
        dom = pathlib.Path(tmp, "dom.html")
        with open(dom, "wb") as out:
            p = subprocess.Popen([CHROME, "--headless=new", "--no-first-run", "--disable-gpu", "--no-sandbox", "--window-size=1400,1000",
                                  "--user-data-dir=" + os.path.join(tmp, "profile"), "--dump-dom", file.as_uri()],
                                 stdout=out, stderr=subprocess.DEVNULL)
        try:
            for _ in range(200):
                found = re.search(r'<script type="application/json" id="probe">(.*?)</script>', dom.read_text(encoding="utf-8", errors="replace"), re.S)
                if found or p.poll() is not None:
                    return found
                time.sleep(0.2)
        finally:
            p.kill()
            p.wait()

    def spend(self, segs, months):
        by = self.data["SPEND_MONTHLY_CH"]
        return sum(ms.get(m, 0) for s in segs for ms in by.get(s, {}).values() for m in months)

    def customers(self, segs):
        credit = dict(config.CREDIT, **{"self-serve": config.CREDIT["primary"]})
        return [(r, credit[r["match"]]) for r in self.data["REV_DETAIL"] if r["seg"] in segs and r["q"] == self.q]

    def test_no_errors(self):
        self.assertEqual(self.seen["errors"], [])

    def test_the_sample_has_a_month_that_is_not_booked(self):
        self.assertLess(self.booked, self.months[-1])         # otherwise the tests below would prove nothing

    def test_cac_divides_the_spend_and_the_customers_of_the_same_months(self):
        for view, segs in (("all", config.segment_keys()), ("self", ["SELF"]), ("com", ["COM"])):
            booked = self.spend(segs, [m for m in self.months if m <= self.booked])
            cust = sum(w for _, w in self.customers(segs))
            title = self.seen[view]["cac"]
            self.assertAlmostEqual(dollars(title.split(" of spend")[0]), booked, delta=0.51, msg=title)
            fit = self.seen[view]["fit"]                        # channel, spend, customers, CAC ...
            for ch, _, n, cac in (r[:4] for r in fit):
                rows = sum(w for r, w in self.customers(segs) if r["ch"] == ch)
                s = sum(self.data["SPEND_MONTHLY_CH"][g].get(ch, {}).get(m, 0) for g in segs for m in self.months if m <= self.booked)
                if rows:
                    self.assertAlmostEqual(s / rows, self.shown(cac), delta=self.shown(cac) * 0.06, msg=(view, ch))
            self.assertAlmostEqual(booked / cust, self.shown(self.seen[view]["tiles"][0].split("ceiling")[0]), delta=booked / cust * 0.06)

    @staticmethod
    def shown(text):
        v = dollars(text)
        return v * 1000 if text.strip().endswith("k") else v

    def test_blended_ltv_cac_pools_each_segments_gross_profit(self):
        gp = 0
        for r, w in self.customers(config.segment_keys()):
            e = config.ECONOMICS[r["seg"]]
            gp += (r["realized"] + r["runrate"] * max(0, e["life"] - r["tenure"])) * e["gm"] / 100 * w
        booked = self.spend(config.segment_keys(), [m for m in self.months if m <= self.booked])
        self.assertIn("%.1f×target" % (gp / booked), self.seen["all"]["tiles"][2])

    def test_a_month_that_is_not_booked_shows_no_customers(self):
        last = [r for r in self.seen["all"]["months"] if r[0].startswith("May")][0]
        self.assertEqual((last[2], last[4], last[5]), ("—", "—", "—"))

    def test_typed_spend_reaches_the_months_the_cac_and_the_conversion_points(self):
        e, before = self.seen["edited"], self.seen["com"]
        total = dollars(e["spend"])
        self.assertGreater(total, 100000)
        self.assertAlmostEqual(sum(dollars(r[1]) for r in e["months"][1:]), total, delta=3)
        self.assertGreater(dollars(e["cac"].split(" of spend")[0]), dollars(before["cac"].split(" of spend")[0]) + 50000)
        # conversion points: leads and CPL per point, so leads x CPL is the spend shown there
        row = next(r for r in self.seen["cpl"] if r[0].startswith("Paid Search"))
        self.assertAlmostEqual(sum(dollars(n) * self.shown(c) for n, c in zip(row[1::2], row[2::2]) if "—" not in n + c), 100000, delta=5000)
        self.assertIn("except Raw Data", self.seen["editText"])

    def test_months_add_up_under_a_stage_filter_too(self):
        e = self.seen["editedBofu"]
        self.assertAlmostEqual(sum(dollars(r[1]) for r in e["months"][1:]), dollars(e["spend"]), delta=3)
        self.assertLess(dollars(e["spend"]), dollars(self.seen["edited"]["spend"]))

    def test_restoring_brings_the_built_numbers_back(self):
        self.assertEqual(self.seen["restored"], self.seen["com"])

    def test_a_blank_cell_in_an_imported_csv_changes_nothing(self):
        def rows(key):
            return {next(c for c in config.CHANNELS if c in " ".join(r)): r for r in self.seen[key] if any(c in " ".join(r) for c in config.CHANNELS)}
        before, after = rows("csvBefore"), rows("csvAfter")
        head = [h.split("  ")[0] for h in self.seen["com"]["rankHead"]]
        spend, leads, opps = (next(i for i, h in enumerate(head) if h.startswith(n)) for n in ("Spend", "Leads", "Opps"))
        self.assertEqual(self.shown(after["Paid Search"][spend]), 4000)
        self.assertGreater(dollars(before["Paid Search"][leads]), 0)
        self.assertEqual(after["Paid Search"][leads:opps + 2], before["Paid Search"][leads:opps + 2])
        self.assertEqual(after["Meta Ads"][spend:opps + 2], before["Meta Ads"][spend:opps + 2])
        self.assertEqual(dollars(after["LinkedIn Ads"][leads]), 0)                       # a typed zero is a value
        self.assertEqual(after["LinkedIn Ads"][spend], before["LinkedIn Ads"][spend])
        self.assertIn("2 rows loaded", self.seen["csvToast"])

    def test_the_customer_count_says_it_is_credit_weighted(self):
        self.assertRegex(self.seen["kpiText"], r"\d customers, credit-weighted")

    def test_a_moved_row_moves_its_months(self):
        m = self.seen["moved"]
        self.assertEqual(self.seen["movedFrom"], "COM")
        self.assertAlmostEqual(dollars(self.seen["com"]["spend"]) - dollars(m["spend"]), self.shown(self.seen["movedAmount"]), delta=100)
        self.assertAlmostEqual(sum(dollars(r[1]) for r in m["months"][1:]), dollars(m["spend"]), delta=3)

    def test_the_two_judgements_have_different_names(self):
        self.assertTrue(self.seen["all"]["rankHead"][-1].startswith("Action (cost per value)"), self.seen["all"]["rankHead"])
        self.assertTrue(self.seen["all"]["fitHead"][-1].startswith("CAC verdict"), self.seen["all"]["fitHead"])


if __name__ == "__main__":
    unittest.main()
