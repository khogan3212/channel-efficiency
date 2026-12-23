"""Every business rule in one place. The pipeline reads this file and build_dashboard.py injects the parts the
page needs, so no script and no line of dashboard JavaScript carries its own copy.

All values are invented for the sample company. Replace them with your own."""

COMPANY = "Northwind"

# ---- calendar ---------------------------------------------------------------------------------------------------
TIMEZONE = "America/Chicago"      # CRM timestamps arrive in UTC; every date is bucketed on this local calendar
HISTORY_START = "2024-04-01"      # first day the dashboard covers
TIE_WINDOW_DAYS = 90              # a paid touch counts for an opportunity created 0 to 90 days later, both ends included
LOCK_DELAY_DAYS = 10              # a quarter can be locked this many days after it ends
WINBACK_GAP_MONTHS = 4            # at least this many consecutive $0 months before a return makes a new acquisition
ACTIVE_RECENT_MONTHS = 2          # an account is active if it paid in any of the last N complete months

# ---- segments ---------------------------------------------------------------------------------------------------
# managed = sold by a rep, measured on opportunities. Not managed = signs up alone, measured on first spend.
SEGMENTS = [
    {"key": "COM",  "name": "Commercial", "managed": True,  "color": "#3B5BDB"},
    {"key": "ENT",  "name": "Enterprise", "managed": True,  "color": "#12A150"},
    {"key": "SELF", "name": "Self-serve", "managed": False, "color": "#8B5CF6"},
]
SELF_SERVE = "SELF"

# ---- routing: which segment a lead belongs to -------------------------------------------------------------------
# 1. the routed team, first match wins   2. the routed rep   3. nobody -> self-serve
TEAM_RULES = [("enterprise", "ENT"), ("strategic", "ENT"), ("commercial", "COM"), ("growth desk", "COM")]
REP_SEGMENT = {
    "rep-101": {"COM": 1.0},
    "rep-102": {"ENT": 1.0},
    "rep-109": {"COM": 0.65, "ENT": 0.35},   # shared pool rep: leads are assigned by a stable hash of the member id
}
OPP_RECORD_TYPES = [("enterprise", "ENT"), ("commercial", "COM")]   # new-business record type -> segment
NEW_BUSINESS_TYPE = "new business"

# ---- channels ---------------------------------------------------------------------------------------------------
CHANNELS = ["Paid Search", "LinkedIn Ads", "Meta Ads", "Programmatic", "Other Paid"]
PLATFORMS = {"google_ads": "Paid Search", "linkedin": "LinkedIn Ads", "meta": "Meta Ads", "programmatic": "Programmatic"}
BLANK_UTM = {"undefined", "null", "none", "[utm_source]", "[utm_medium]"}

# A touch is paid only when a word of its utm_medium says so: one of these, or any word that starts with "paid". Organic
# social (linkedin / social) and email (linkedin / email) therefore never count, whatever the source. An unpaid word wins.
PAID_MEDIUM_WORDS = {"cpc", "ppc", "cpm", "cpv", "pmax", "display", "retargeting", "sponsored"}
UNPAID_MEDIUM_WORDS = {"organic", "referral", "non", "not"}

# Which paid channel it is. Checked in order, first match wins. A rule matches when ANY of its conditions does.
CHANNEL_RULES = [
    {"channel": "LinkedIn Ads", "source_has": ["linkedin"]},
    {"channel": "Meta Ads",     "source_has": ["facebook", "instagram", "meta"]},
    {"channel": "Other Paid",   "source_has": ["youtube", "reddit"], "medium_is": ["paid-video"]},
    {"channel": "Paid Search",  "source_is": ["google", "google-ads", "bing"], "medium_is": ["cpc", "ppc", "pmax"], "medium_has": ["paid-search"]},
    {"channel": "Programmatic", "source_is": ["signal-workflow", "display-network"], "medium_has": ["paid-signal", "paid-display"]},
    {"channel": "Other Paid",   "medium_has": [""]},                                     # any other paid medium
]
# Account-level intent signal, not a form fill. It can support an opportunity but it is never a lead.
WORKFLOW_SIGNAL = {"source": "signal-workflow", "medium": "paid-signal"}

# ---- conversion points ------------------------------------------------------------------------------------------
CONVERSION_POINTS = ["Demo Request", "Live Chat", "Free Trial", "Webinar", "Guide", "Other"]
CAMPAIGN_TYPE_TO_POINT = {
    "demo request": "Demo Request", "demo form": "Demo Request", "live chat": "Live Chat", "trial signup": "Free Trial",
    "webinar": "Webinar", "partner webinar": "Webinar", "guide download": "Guide",
}

# ---- credit -----------------------------------------------------------------------------------------------------
# primary       the opportunity's primary contact filled a paid form
# account-only  somebody else at the account did
# influenced    the account only shows workflow signals
CREDIT = {"primary": 1.0, "account-only": 0.6, "influenced": 0.2}

# ---- spend -> segment, used only when a campaign has no leads in the quarter ------------------------------------
# campaign names look like  region_segment_offer_stage_theme
TAXONOMY = {"separator": "_", "segment_position": 1, "tokens": {"cm": "COM", "en": "ENT", "ss": "SELF"}}
CAMPAIGN_SEGMENT = {("Paid Search", "legacy search - category"): "COM"}            # hand map for older names
SEGMENT_KEYWORDS = [("enterprise", "ENT"), ("trial", "SELF"), ("signup", "SELF")]
CHANNEL_DEFAULT_SEGMENT = {"Paid Search": "SELF", "LinkedIn Ads": "ENT", "Meta Ads": "COM", "Programmatic": "COM",
                           "Other Paid": "COM"}

# ---- funnel stage -----------------------------------------------------------------------------------------------
STAGES = ["TOFU", "MOFU", "BOFU"]
STAGE_TOKENS = {"tofu": "TOFU", "mofu": "MOFU", "bofu": "BOFU"}                    # standalone token in the name
STAGE_KEYWORDS = [("trial", "BOFU"), ("demo", "BOFU"), ("guide", "MOFU"), ("webinar", "MOFU"), ("awareness", "TOFU")]
STAGE_BY_POINT = {"Demo Request": "BOFU", "Live Chat": "BOFU", "Free Trial": "BOFU", "Webinar": "MOFU", "Guide": "MOFU"}

# ---- unit economics: starting values for the calculator on the LTV tab ------------------------------------------
# acv = monthly revenue per customer, gm = gross margin %, life = average lifetime in months
ECONOMICS = {
    "COM":  {"acv": 2600, "gm": 71, "life": 14},
    "ENT":  {"acv": 6900, "gm": 83, "life": 22},
    "SELF": {"acv": 210,  "gm": 66, "life": 8},
}
TARGET_LTV_CAC = 2.5

# ---- how the dashboard turns numbers into a verdict -------------------------------------------------------------
VERDICT = {
    "thin_share": 0.05,        # under this share of spend and of value a channel is Thin, not judged
    "no_customer_share": 0.06, # this share of spend with no customer at all -> Cut
    "scale_cost": 0.75,        # cost per value $ at or below this multiple of the blended cost -> Scale
    "cut_cost": 1.45,          # at or above this multiple -> Cut
    "band": 0.35,              # table cells are coloured when this far better or worse than the blended figure
    "cac_efficient": 0.70,     # CAC at or below this share of the ceiling is Efficient
    "cac_at_risk": 1.25,       # CAC up to this multiple of the ceiling is At risk, above it Over ceiling
    "half_cost_move": 8,       # % change in unit cost between the two halves that counts as a move
    "half_spend_move": 18,     # % change in spend between the two halves that counts as a move
    "point_gap": 12,           # points between share of spend and share of opportunities worth calling out
    "min_leads": 15,           # smallest sample for a "cheapest" call-out
    "min_opps": 4,
    "min_spend": 1500,
}


def segment_keys():
    return [s["key"] for s in SEGMENTS]


def managed_segments():
    return [s["key"] for s in SEGMENTS if s["managed"]]


def for_dashboard():
    """The subset the page needs, as plain JSON types."""
    return {
        "company": COMPANY, "segments": SEGMENTS, "selfServe": SELF_SERVE, "channels": CHANNELS,
        "points": CONVERSION_POINTS, "credit": CREDIT, "stages": STAGES, "stageTokens": STAGE_TOKENS,
        "stageKeywords": STAGE_KEYWORDS, "stageByPoint": STAGE_BY_POINT, "economics": ECONOMICS,
        "targetRatio": TARGET_LTV_CAC, "verdict": VERDICT, "tieDays": TIE_WINDOW_DAYS, "lockDays": LOCK_DELAY_DAYS,
    }
