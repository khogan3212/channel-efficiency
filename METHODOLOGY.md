# How the numbers are made

Every name, amount and threshold on this page is invented sample data. The rules below are the ones the pipeline applies. Their values are set in `config.py`.

## Leads

- One paid campaign member response is one lead. Form fills only: a workflow signal means the account was active, not that somebody asked for something.
- The channel comes from `utm_source` and `utm_medium`. The date is the response date on the local calendar.
- The conversion point is the CRM campaign type.
- The ad format comes from the ad id in `utm_content`. If that id is unknown, the format is borrowed from other ads of the same campaign, then from the channel.

## Segments

- A lead belongs to the segment of the team it was routed to, else the segment of its rep's team. A lead nobody was routed to is self-serve.
- An opportunity takes the segment of its own record type.
- Spend follows the leads: a campaign's spend in a quarter is divided across segments the way its leads in that quarter were. A campaign with no leads goes by the token in its name, then by a keyword, then by its channel's default.

## Attribution

An opportunity is tied to paid media when its account had a paid touch 0 to {{tie_days}} days before it was created, both ends included. The strongest tier wins, and within a tier the most recent touch.

{{credit_table}}

Self-serve customers have no opportunity and count as primary. Leads and spend carry no credit.

## Conversion-point spend

Spend by conversion point follows the leads' campaign type, the same field that gives leads and opportunities theirs.

1. The campaign's own leads that quarter.
2. The channel's lead mix that quarter.
3. The landing page of the ad, when the channel had no leads at all.

Every split is made in cents and adds back to the source total.

## Revenue

- **Realized** is revenue booked since the customer was acquired, counted in the month it was booked. Churned customers keep what they paid.
- **Expected** is run-rate × months left: lifetime minus tenure, never below zero, worked out customer by customer. Only customers still paying have a run-rate.
- A managed customer is an account with a credited opportunity that has started to pay. A self-serve customer first paid 0 to {{tie_days}} days after a paid form fill and has no recent opportunity.
- An account that comes back after at least {{winback_gap}} months without revenue is acquired again. Only revenue after the return counts.

## Economics

- LTV = monthly revenue × gross margin × lifetime.
- Maximum CAC = LTV ÷ target LTV:CAC. A view over several segments blends their ceilings by the customers in view, for each channel and for the total.

## Frozen and locked quarters

- History is frozen once. From then on it is data, and a later rule change moves only the live window.
- A quarter can be locked {{lock_days}} days after it ends. Its spend and its leads are snapshotted and never read from the sources again.
- Outcomes are not locked. Opportunities on locked leads keep moving through their stages, and revenue keeps accruing.
- All sources stop on the same cutoff day. Finance books whole months, so customers and revenue stop at the last complete month.
