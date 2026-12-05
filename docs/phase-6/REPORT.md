# Does a neural forecast improve day-ahead wind contracting?

**The historical comparison is inconclusive.** At the registered £70/MWh strike and risk weight of 0.25, the neural policy gained an estimated £874.83 per delivery day in realised utility over the conventional WINDFOR residual policy. The paired 95% interval spans −£1,691.58 to +£3,092.18 per day. This study gives insufficient evidence to replace WINDFOR as the reference for this hypothetical GB portfolio. [Registered decision rule](../phase-4/protocol.json) · [Independent ledger replay](../phase-4/independent-score.json)

## What the producer decides

At 10:00 Europe/London on the day before delivery, the producer chooses a single fraction of the next day's forecast wind shape to sell at an illustrative fixed price. The model takes the latest eligible WINDFOR publication for each UTC hour and applies it to both half-hours. Aligning by UTC preserves the distinct settlement periods when the clocks change. Generation and imbalance price enter as outcomes only after the decision. [As-of convention](../phase-2s/PROTOCOL.md) · [Phase 4 forecast audit](../phase-4/predictor-evidence.json)

For each half-hour, the portfolio generates an uncapped 1/200 share of national wind in MWh. The contract basis divides the national forecast in MW by 400 to account for both portfolio share and half-hour duration, then clips the result to 0–50 MWh. For contracted energy **C**, generated energy **G**, strike **K** and signed imbalance price **P**, gross revenue is **K × C + P × (G − C)**. A shortfall at a positive price costs the producer money. A negative price reverses that cash-out sign. Daily revenue sums these half-hours. [Settlement protocol](../phase-4/protocol.json)

The seasonal baseline uses historical seasonal distributions. The WINDFOR residual model centres generation on the published wind forecast and adds historical forecast errors. Both conventional models use a seasonal price distribution. The registered neural network estimates distributions for wind and price. The frozen models use paired historical ranks to preserve dependence across wind, price and time. On chronological validation, the neural model scored worse than WINDFOR for both wind and price on the continuous ranked probability score, which measures the accuracy of a predictive distribution. Its decision utility on validation was also lower by £4,788.25 per delivery day. [Forecast comparison](../phase-3/HANDOVER.md) · [Independently replayed validation utility](../phase-4/validation-ledger-replay.json)

## The historical holdout

The fit, calibration and validation datasets all end before the holdout begins. The models were fitted retrospectively, and holdout outcomes stayed sealed until the daily hedge decisions were frozen. Each optimised policy chose its daily hedge on simulated paths by maximising mean revenue minus the registered risk weight times expected shortfall of loss. Before historical outcomes were opened, an independent computational reviewer signed the commitments to code, model artifacts, decisions, eligible calendar and bootstrap draws. The authorised scoring event covered every eligible day from 1 November 2025 to 31 October 2026, giving 365 days and 17,520 half-hours. An independent replay checked the resulting ledger aggregates. [Signed permit](../phase-4/permit.json) · [Signature](../phase-4/permit.json.sig) · [Calendar](../phase-4/predictor-evidence.json) · [Independent replay](../phase-4/independent-score.json)

All values below are **£ per delivery day** on the same historical outcomes. Realised utility uses mean daily gross revenue minus 0.25 times realised expected shortfall (ES). ES averages signed loss, defined as minus revenue, over the worst 5% of days, including fractional weight at the boundary. A negative ES means gross revenue averaged above zero even in that tail. [Five-policy aggregate, primary condition `70/0.25`](../phase-4/test.json) · [Independently reproduced figures](../phase-4/independent-score.json)

| Contract rule | Mean gross revenue | 95% ES of loss | Realised utility |
|---|---:|---:|---:|
| WINDFOR residual hedge | 96,757.97 | −27,514.38 | 103,636.56 |
| Neural hedge | 97,577.44 | −27,735.79 | 104,511.39 |
| No advance sale | 97,807.98 | −24,730.28 | 103,990.54 |
| Constant 50 MW (25 MWh per half-hour) | 58,663.11 | 58,417.77 | 44,058.67 |
| Sell the full clipped forecast basis | 68,842.70 | −8,474.24 | 70,961.26 |

Selling nothing ahead had the highest mean revenue. The neural policy had the highest observed utility once tail losses were included. To quantify uncertainty in the registered neural–WINDFOR difference, the study resampled the same seven-day blocks for both policies and recomputed mean and ES in each draw. This keeps each day's weather and prices paired and preserves short runs of dependence. The primary interval includes zero, as do the three- and fourteen-day block sensitivities. Only 18.25 day-equivalents determine the holdout tail. The ordering of the point estimates cannot establish a directional advantage. [Bootstrap rule](../phase-4/protocol.json) · [Paired interval estimates](../phase-4/independent-score.json)

## What transfers to practice

The study uses Elexon's archived WINDFOR forecast, national FUELHH generation and indicative DISEBSP imbalance prices. The archive establishes the selected price revisions for retrospective settlement. Availability of those exact revisions at historical training time remains unproved. A national wind share smooths site-level variation, and the gross calculation omits fees, execution costs and plant operating constraints. The result applies to the stated historical portfolio and illustrative contract. A new confirmatory comparison would require a fresh holdout. [Data and custody limitations](../phase-4/HANDOVER.md#scope-and-custody)

The public Decision Journal shows forecast summaries, simulated hedge choices and the frozen historical benchmark. Its four example dates let readers inspect the decision and both clock changes. The standalone and recorded walkthrough can be opened from the project README. [Public demo and reproduction commands](../../README.md#open-the-decision-journal) · [Distribution inventory](../phase-5/preview/inventory.json)

Contains BMRS data © Elexon Limited copyright and database right 2026. [Elexon BSC Open Data Licence](https://www.elexon.co.uk/bsc/data/open-data-requests/bsc-open-data-licence/)
