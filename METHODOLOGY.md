# How the numbers are made

Every name, amount and threshold on this page is invented sample data. The rules below are the ones the pipeline applies. Their values are set in `config.py`.

## Leads

- One paid campaign member response is one lead. Form fills only: a workflow signal means the account was active, not that somebody asked for something.
- A touch is paid only when its `utm_medium` says so: `cpc`, `paid-social`, `sponsored-email` and the like. Organic social, email and untagged visits never count, whatever the source.
- The channel comes from `utm_source` and `utm_medium`. The date is the response date on the local calendar, not the day the person was added to the campaign.
- The conversion point is the CRM campaign type.
- The ad format comes from the ad id in `utm_content`. If that id is unknown, the lead takes the format its campaign spent most on that quarter, else it stays Unknown. An opportunity whose touch is Unknown borrows the format of the account's latest known touch in the same channel.

## Segments

- A lead belongs to the segment of the team it was routed to, else the segment of its rep's team. A lead nobody was routed to is self-serve.
- An opportunity takes the segment of its own record type.
- Spend follows the leads: a campaign's spend in a quarter is divided across segments the way its leads in that quarter were. A campaign with no leads goes by the token in its name, then by a keyword, then by its channel's default.
- Platform credits and refunds are negative spend. They lower the campaign's month and quarter like any other row.

## Attribution

An opportunity is tied to paid media when its account had a paid touch 0 to {{tie_days}} days before it was created, both ends included. The strongest tier wins, and within that tier the most recent touch gets the credit. A primary opportunity is therefore credited to the primary contact's own form fill, even when a colleague filled in another one later.

{{credit_table}}

Self-serve customers have no opportunity and count as primary. They are credited to the **earliest** paid form fill in the {{tie_days}} days before their first payment, because that is the one that brought the account in. Opportunities use the latest touch, so the two rules differ on purpose.

Leads and spend carry no credit.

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

- CAC = spend ÷ customers acquired, over the same months. Customers are credit-weighted, with the credit in the table above, so the count is lower than the number of accounts. Finance books whole months, so spend in a month that is not booked yet is left out of every CAC, LTV:CAC and payback on the page. It stays in Total spend, cost per opportunity and cost per value dollar.
- Actual LTV:CAC = gross profit of the customers acquired in the period, realized plus expected, ÷ that same spend. Each customer counts at the gross margin of its own segment.
- LTV = monthly revenue × gross margin × lifetime.
- Maximum CAC = LTV ÷ target LTV:CAC. A view over several segments blends their ceilings by the customers in view, for each channel and for the total.

## Two judgements per channel

They answer different questions and can disagree.

- **Action (cost per value)** compares channels with each other: cost per value dollar against the blended figure. It says where the next dollar should go.
- **CAC verdict** compares a channel with its own ceiling. It says whether the channel pays for itself.

A channel can be Efficient on CAC and still be Cut in the ranking, because the others return far more per dollar. A channel over its CAC ceiling is Cut in the ranking too, unless it is Thin: too small to judge.

## Typed numbers

- A spend figure typed under Edit data scales the months, conversion points and ad formats behind it, on every tab except Raw Data. Spend typed where the build had none has no campaign, so it stays out of conversion points and ad formats.
- Typed leads, opportunities, wins and revenue change the summary tiles and the ranking only.

## Frozen and locked quarters

- History is frozen once. From then on it is data, and a later rule change moves only the live window.
- A quarter can be locked {{lock_days}} days after it ends. Its spend and its leads are snapshotted and never read from the sources again.
- Outcomes are not locked. Opportunities on locked leads keep moving through their stages, and revenue keeps accruing.
- All sources stop on the same cutoff day. Finance books whole months, so customers and revenue stop at the last complete month.
