# Channel efficiency

**[Open the live dashboard](https://khogan3212.github.io/channel-efficiency/sample-dashboard.html)**

![The dashboard: spend, revenue and customer cost for the selected quarters](images/screenshot.png)

A Python pipeline and a one-page dashboard that answer one question: which paid channels produce pipeline and customers at a cost the business can afford?

Ad spend and CRM campaign members go in. The pipeline works out each lead's segment, channel, conversion point and funnel stage, ties opportunities to paid leads, joins revenue, freezes closed quarters, checks its own output, and writes a self-contained HTML page.

This is a work project that was refreshed weekly. This version keeps the pipeline and dashboard code, cleaned for sharing. The company, the data and every business value are invented.

## Run it

Python 3.9 or later, no packages.

```
./run_demo.sh                               # writes demo/channel-efficiency-dashboard.html
python3 -m unittest discover -s tests       # offline
```

`tests/test_page.py` opens the sample page in headless Chrome and checks its arithmetic. It is skipped where Chrome is not installed.

To look without running anything, open `sample-dashboard.html`. It is the page the demo builds.

The demo runs the life of the pipeline with a pinned clock: freeze 2024, build in April, lock Q1, build again in May, then check that Q1 did not move even though the sample CRM was edited in between.

## How it works

| Step | File | What it does |
| --- | --- | --- |
| 0 | `data_window.py` | One cutoff date for every source |
| 1 | `load_spend.py` | Live ad spend, plus the snapshots of locked quarters |
| 2 | `cm_etl_forward.py` | Leads and opportunities, using the rules in `attribution.py` |
| 3 | `cm_convspend.py` | Splits each campaign's spend across segments the way its leads were split |
| 4 | `cm_finance_forward.py` | Customers, booked revenue, run-rate, expected revenue |
| 5 | `merge_dashboard_data.py` | Frozen history plus the live window |
| 6 | `apply_method_c.py`, `build_monthly_spend.py` | Spend by conversion point, then by month and funnel stage |
| 7 | `build_dashboard.py` | Fills the HTML template |
| 8 | `reconcile.py`, `weekly_check.py` | Checks the page before it replaces the live one |

`build_forward.sh` runs all of it. If a check fails, the live page is left alone.

**Attribution.** An opportunity counts when its account had a paid touch in the 90 days before it was created. It is credited once, at the strongest tier: the primary contact filled a form, somebody else at the account did, or the account only showed intent signals. The latest touch of that tier gets the credit. Self-serve customers have no opportunity, so their earliest paid form fill does.

**Closed quarters.** `freeze_history.py` turns the past into data once, so a later rule change cannot rewrite it. `lock_quarter.py` then snapshots each quarter's spend and leads after it closes. Opportunities and revenue on those leads keep moving.

**Money.** Every split uses the largest-remainder method, so parts always add back to the source total to the cent. Platform credits are negative spend and are split the same way.

**CAC.** Finance books whole months, while spend runs to the cutoff. Every CAC divides by its customers the spend of the same booked months, so a month in progress cannot make it look worse.

**Reconciliation.** `reconcile.py` reads the numbers back out of the finished page and compares its rows with every total the build produced, for every segment, channel and quarter. It then adds up the raw source rows on its own, without the pipeline's loaders, and compares spend, leads and revenue with the page. The last demo build runs about 2,900 comparisons. Opportunities have no raw total to compare with, because which of them count is the attribution rule itself.

The rules are written out in `METHODOLOGY.md`, which is also a tab on the page. Segments, routing, channel rules, credit, economics and thresholds are all in `config.py`.

## What is real and what is not

- **Real:** the file layout, the pipeline steps, the attribution and spend logic, the freeze and lock design, the reconciliation, and the dashboard.
- **Invented:** the company, every account, campaign, amount and date in `sample_data/`, and every value in `config.py`, including the credit weights, economics and verdict thresholds. Do not read them as recommendations.
- **Replaced:** the source layer. The original pulled from a CRM, a finance warehouse and ad platforms through internal services. `sources.py` now reads CSV files.

To use your own data, replace the function bodies in `sources.py` and keep the row shapes listed at the top of that file. Those functions would need your own credentials. Then edit `config.py`, run `freeze_history.py` once, and run `build_forward.sh` on a schedule.

Tabs that depended on other internal feeds (media plan, keywords, creative, geography, audiences) are not included.

## Limits

- A blended CAC ceiling over several segments depends on the customer mix in view. Pick one segment for a firm answer.
- Spend numbers typed into the page are spread over months, conversion points and ad formats in the proportions of the built data. Typed leads, opportunities, wins and revenue change only the summary tiles and the ranking.
- A credit or restatement that arrives after its quarter is locked is not picked up. That is what the lock is for.
- Edits and moved rows are saved in the browser only.
