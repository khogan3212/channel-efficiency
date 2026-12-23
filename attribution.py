"""The attribution rules, used by the ETL, the finance step and the quarter lock so they cannot disagree."""
import hashlib
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import config
import data_window as W

_TZ = ZoneInfo(config.TIMEZONE)
_TEST = re.compile(r"\btest\b", re.I)     # whole word: "Test Co" is a test record, "Contest Labs" and "Latest Inc" are not
MATCH_RANK = {"primary": 3, "account-only": 2, "influenced": 1}


def nz(x):
    return (x or "").strip().lower()


def local_date(s):
    """CRM timestamps are UTC and become a local calendar date. A bare date has no time, so it is never shifted."""
    if not s:
        return None
    if len(s) == 10:
        return date.fromisoformat(s)
    return datetime.fromisoformat(s.replace("Z", "")[:19]).replace(tzinfo=timezone.utc).astimezone(_TZ).date()


def is_test_record(name):
    return bool(_TEST.search(name or ""))


# ---- channel ----------------------------------------------------------------------------------------------------
def is_paid_medium(med):
    """Only the medium can say a click was paid for. The source cannot: linkedin / social and linkedin / email are free."""
    words = [w for w in re.split(r"[^a-z0-9]+", nz(med)) if w]
    if any(w in config.UNPAID_MEDIUM_WORDS for w in words):
        return False
    return any(w.startswith("paid") or w in config.PAID_MEDIUM_WORDS for w in words)


def channel_of(src, med):
    """The paid channel of a touch, or None when it was not paid for."""
    s, m = nz(src), nz(med)
    s = "" if s in config.BLANK_UTM else s
    m = "" if m in config.BLANK_UTM else m
    if not is_paid_medium(m):
        return None
    for rule in config.CHANNEL_RULES:
        if (s in rule.get("source_is", ()) or m in rule.get("medium_is", ())
                or any(k in s for k in rule.get("source_has", ())) or any(k in m for k in rule.get("medium_has", ()))):
            return rule["channel"]
    return None


def is_workflow(src, med):
    return nz(src) == config.WORKFLOW_SIGNAL["source"] or nz(med) == config.WORKFLOW_SIGNAL["medium"]


def cpoint(campaign_type):
    return config.CAMPAIGN_TYPE_TO_POINT.get(nz(campaign_type), "Other")


# ---- segment ----------------------------------------------------------------------------------------------------
def route_segment(team, rep, member_id):
    """The team the lead was routed to, then the rep, then self-serve. A shared rep's leads are divided by a hash of
    the member id, so a lead lands in the same segment on every run and in every order."""
    t = nz(team)
    for key, seg in config.TEAM_RULES:
        if key in t:
            return seg
    shares = config.REP_SEGMENT.get(nz(rep))
    if shares:
        x = int(hashlib.sha256(str(member_id).encode()).hexdigest()[:8], 16) / 0x100000000 * sum(shares.values())
        for seg, w in shares.items():
            x -= w
            if x < 0:
                return seg
    return config.SELF_SERVE


def opp_segment(record_type):
    r = nz(record_type)
    if config.NEW_BUSINESS_TYPE not in r:
        return None
    return next((seg for key, seg in config.OPP_RECORD_TYPES if key in r), None)


# ---- opportunity value ------------------------------------------------------------------------------------------
def monthly_value(total_amount, monthly_budget, start, end):
    """Contracted monthly budget if there is one, else the total spread over the contract term (12 months if unknown)."""
    mb, ta = float(monthly_budget or 0), float(total_amount or 0)
    if mb > 0:
        return mb
    if ta <= 0:
        return 0.0
    if start and end and end > start:
        days = (date.fromisoformat(end[:10]) - date.fromisoformat(start[:10])).days
        return ta / max(1, round(days / 30.44))
    return ta / 12.0


# ---- ad format --------------------------------------------------------------------------------------------------
class Formats:
    """Ad format of a lead: the ad itself if utm_content identifies it, else the campaign's dominant format that quarter,
    else Unknown. Unknown stays in every total and is left out of the format breakdown."""

    def __init__(self, spend_rows, ad_formats):
        cost = defaultdict(lambda: defaultdict(float))
        for r in spend_rows:
            cost[(r["ch"], nz(r["camp"]), r["q"])][r["fmt"]] += r["spend"]
        self.campaign = {k: max(sorted(v.items()), key=lambda kv: kv[1])[0] for k, v in cost.items()}
        self.ad = {ch: {nz(k): v for k, v in m.items()} for ch, m in ad_formats.items()}

    def of(self, channel, campaign, content, quarter):
        ct = nz(content)
        if "leadgen" in ct or "lead generation" in ct:
            return "Lead Gen Form"
        return (self.ad.get(channel, {}).get(ct)
                or self.campaign.get((channel, nz(campaign), quarter)) or "Unknown")


# ---- the tie ----------------------------------------------------------------------------------------------------
def tie_opp(touches, opp_date, primary_contacts):
    """Credit one opportunity from its account's paid touches. Returns (tier, touch) or None.

    A touch counts when it happened 0 to TIE_WINDOW_DAYS before the opportunity was created. A real form fill always
    beats a workflow signal: primary contact, then anyone at the account, then workflow signals alone. The most recent
    touch OF THE WINNING TIER gives the opportunity its channel, campaign and conversion point: a primary credit goes to
    the primary contact's own form fill, even when a colleague filled one later."""
    lo = opp_date - timedelta(days=config.TIE_WINDOW_DAYS)
    live = [t for t in touches if lo <= t["date"] <= opp_date]
    if not live:
        return None
    # ties on the same day are broken by member id, so the result does not depend on row order
    latest = lambda ts: max(ts, key=lambda t: (t["date"], t["id"]))
    inbound = [t for t in live if not t["workflow"]]
    if not inbound:
        return "influenced", latest(live)
    own = [t for t in inbound if t["contact"] in primary_contacts]
    return ("primary", latest(own)) if own else ("account-only", latest(inbound))


def tie_format(touch, touches, opp_date):
    """The credited touch's format. If it is unknown, borrow the most recent known one from the same channel."""
    if touch["fmt"] != "Unknown":
        return touch["fmt"]
    lo = opp_date - timedelta(days=config.TIE_WINDOW_DAYS)
    same = [t for t in touches if t["ch"] == touch["ch"] and lo <= t["date"] <= opp_date and t["fmt"] != "Unknown"]
    return max(same, key=lambda t: (t["date"], t["id"]))["fmt"] if same else "Unknown"


def qlabel(d):
    return W.qlabel(d)
