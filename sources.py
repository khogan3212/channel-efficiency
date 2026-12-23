"""The source layer: the only module that knows where data comes from.

The original pipeline read a CRM, a finance warehouse and four ad platforms through internal services. Here each
function reads a sample file. To plug in a real source, replace a function body and keep its name, arguments and row
shape; nothing downstream changes. Credentials belong in the environment, never in this repo.

  function               row
  campaign_members       id, created_date, responded_date, contact_id, account_id, campaign_name, campaign_type,
                         utm_source, utm_medium, utm_campaign, utm_content, utm_term          (stamped on the member)
                         contact_utm_* (the contact's latest values), routed_team, routed_rep
  opportunities          id, name, record_type, account_id, created_date, close_date, stage, total_amount,
                         monthly_budget, contract_start, contract_end
  primary_contacts       {opportunity id: set of contact ids}
  account_names          {account id: name}
  revenue_monthly        account_id, month (YYYY-MM), revenue, first_spend_date
  ad_spend               date, platform, campaign, landing_offer, ad_format, spend
  ad_formats             {channel: {ad or creative id: format}}

`as_of` is the day the question is asked. A live source answers as of now; the sample files carry dated changes, so
the demo can show what a refresh saw in April and what it sees in May.

`raw_rows` hands a source over untouched. Only reconcile.py uses it, to add up totals that owe nothing to the functions
above. With real sources, point it at a separate export of the same systems."""
import csv
import os

import paths
from attribution import local_date


def raw_rows(name):
    with open(os.path.join(paths.SOURCE, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def campaign_members(response_lo, as_of):
    """Every member that responded on or after response_lo and existed on the as-of day. The lower bound is the RESPONSE
    date, the date a lead is counted on: a member can be added to a campaign months before it responds."""
    rows = {r["id"]: r for r in raw_rows("campaign_members.csv")
            if local_date(r["responded_date"] or r["created_date"]) >= response_lo and local_date(r["created_date"]) <= as_of}
    for e in raw_rows("crm_edits.csv"):                   # someone changed the record later
        if e["edited_on"] <= as_of.isoformat() and e["member_id"] in rows:
            rows[e["member_id"]][e["field"]] = e["value"]
    return sorted(rows.values(), key=lambda r: r["id"])


def opportunities(as_of):
    out = []
    for r in raw_rows("opportunities.csv"):
        if local_date(r["created_date"]) > as_of:
            continue
        if not r["close_date"] or r["close_date"] > as_of.isoformat():
            r["stage"], r["close_date"] = "Evaluation", ""      # not closed yet on that day
        out.append(r)
    return sorted(out, key=lambda r: r["id"])


def primary_contacts():
    out = {}
    for r in raw_rows("contact_roles.csv"):
        if r["is_primary"].lower() == "true":
            out.setdefault(r["opportunity_id"], set()).add(r["contact_id"])
    return out


def account_names():
    return {r["id"]: r["name"] for r in raw_rows("accounts.csv")}


def revenue_monthly(last_month):
    return [r for r in raw_rows("revenue_monthly.csv") if r["month"] <= last_month]


def ad_spend(lo, hi):
    return [r for r in raw_rows("ad_spend.csv") if lo.isoformat() <= r["date"] <= hi.isoformat()]


def ad_formats():
    return paths.jload(os.path.join(paths.SOURCE, "ad_formats.json"))
