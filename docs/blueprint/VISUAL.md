# ISOBAR · Visual blueprint 1.0

**Recommended direction B, Decision journal.** The contract, price assumption and decision cutoff remain visible while the analyst moves from a distribution to an individual cashflow and then to its evidence. A first-time reviewer can follow that argument on a phone. Direction A gives an experienced analyst a denser single-screen readout. This is an engineering recommendation awaiting CEO selection. Usability with analysts has yet to be tested.

![Two rendered first screens using the same four-path design fixture. Direction A is the dark terminal above. Direction B is the light journal below.](mockups/directions.jpg)

### Compare the first screens

| Direction | What the analyst can do on arrival | Trade-off | Full-size review |
|---|---|---|---|
| A · Research terminal | Read the date, cutoff, hedge, risk preference, band, three quantiles and commitment together. Permanent left navigation and a wide ledger support scanning. | Several simultaneous readouts compete with the main decision on a first visit. | [Terminal overview](mockups/a-terminal.svg) |
| B · Decision journal | Read the proposed hedge beside its moving uncertainty band, see the assumptions and follow one named next action to the underlying evidence. | Comparing several periods takes an extra selection. The open section menu replaces permanent navigation on a phone. | [Journal overview](mockups/b-overview-desktop.svg) · [Phone](mockups/b-overview-narrow.svg) |

Both show the same synthetic 15 January 2025 case, 100 MW capacity, £70/MWh contract, candidate D−1 10:00 London cutoff, 51% hedge, SP25 selection and distribution. The date also appears in the [Phase 0 recheck](PHASE-0-RECHECK.md). Every plotted value here comes from the constructed equations below. The four paths describe illustration geometry only. No benchmark has a score. No model fit or live feed participated in a mockup.

## Six-screen review

The research workspace opens on Overview. An eventual public entry page explains the hypothetical contracting problem and opens a qualified replay. The Evidence view owns source and revision inspection. The public entry page is outside this six-screen export.

| Screen | Analyst question and intervention | Desktop | Narrow |
|---|---|---|---|
| Overview | Choose an eligible delivery date, inspect the shared price and capacity, move the half-hour cursor along the generation fan, then inspect forecast. | [Open](mockups/b-overview-desktop.svg) | [Open](mockups/b-overview-narrow.svg) |
| Forecast | Read the entire CDF at the selected period. Compare lower quantile, median, upper quantile and the common contract basis. Changing period updates both chart and readout. | [Open](mockups/b-forecast-desktop.svg) | [Open](mockups/b-forecast-narrow.svg) |
| Scenarios | Choose a path. The same path ID and UTC cursor highlight generation and signed price on separate aligned axes. The detail card computes that path’s signed imbalance cashflow. | [Open](mockups/b-scenarios-desktop.svg) | [Open](mockups/b-scenarios-narrow.svg) |
| Decision | Choose a registered risk weight. Read the resulting hedge and period volume against mean revenue and loss CVaR. Selecting a frontier point previews its policy. Persisting a research comparison requires an explicit selection with the run ID. | [Open](mockups/b-decision-desktop.svg) | [Open](mockups/b-decision-narrow.svg) |
| Benchmarks | Inspect common eligible days, marginal scores, decision metrics and paired intervals. Each unavailable result reads *Unscored*. In a qualified release show winner, loss, tie or inconclusive according to the frozen rule. | [Open](mockups/b-benchmarks-desktop.svg) | [Open](mockups/b-benchmarks-narrow.svg) |
| Evidence | Inspect evidence class and revision, model/split, issue/availability and cutoff. Follow up to the immutable manifest, unit, source URL, licence and SHA-256 where present. Unknown availability has an explicit exclusion reason. | [Open](mockups/b-evidence-desktop.svg) | [Open](mockups/b-evidence-narrow.svg) |

**Navigation contract.** Preserve `{run_id, evidence_class, date, delivery_start_utc, scenario_id, risk_weight, policy}` in the read-only workspace state and back/forward history. Persist only selections valid for the new run/date. Announce any reset in text. Every screen has direct section navigation, plus a single next action. A linked path is one joint trajectory. A line brush or keyboard period adjustment must reuse its ID on both plots. The replay offers a table equivalent carrying timestamps, units, candidate weights and full-precision numbers. Hover is optional. UTC identifies repeated local hours on autumn clock changes.

## Design contract

| Component | Specification |
|---|---|
| Shell | Desktop width 1,260 px, 48 px margins, 742 px analytical pane, 19 px gutter, 403 px decision pane. At compact widths stack assumptions, chart/table, interpretation and action. At 390×844 the initial viewport shows the question, source class, assumptions and primary chart. Secondary detail is reachable by normal vertical scrolling. Exports contain the complete 1,172 px page, or 1,227 px for the two scenario axes. Desktop is 825 px tall, or 880 px for scenarios. |
| Typography | STIX Two Text for questions, chart titles and large decision values, Helvetica Neue for UI prose, Menlo for provenance, times and numeric columns. Local fallbacks for implementation are Georgia, Arial and monospace respectively. Page titles 56/36 px desktop/narrow, module titles 25–31 px, primary data 42–49 px, body 14–18 px, axis labels 10–12 px. An enlarged table provides exact values. No font downloads are required for the exports. |
| Palette | Paper `#F5F3EB`, analytical panel `#FCFBF6`, ink `#172E2A`, secondary `#425D55`, deep green `#123B34`, active teal `#006859`, uncertainty fill `#D8E8D9`, clay `#9E4730`, decision emphasis `#DFEDAC`, hairline `#B9C6BC`. On tested backgrounds the ink, secondary text, teal, clay and decision emphasis have contrast ratios 12.94, 6.92, 6.49, 5.56 and 9.90 respectively. |
| Rhythm and controls | 4 px base spacing, 16–24 px group gutters, 32–48 px section spacing. Use 44×44 px minimum interactive hit areas, including chart controls. Static button plates show a 42 px painted area with 2 px of surrounding hit space available. Revealing a section uses a heading plus active underline, and a radio/list equivalent for risk weights and paths. |
| Charts | Show a signed scale and unit on every monetary/price axis. Energy is MWh per half-hour on fixed 0–50 MWh bounds. Price can cross zero. Use the same x scale on both path charts. Median is solid, contract basis is dashed, 10–90% fill is named in the legend. Show explicit breaks for unavailable periods. Show raw markers, labels and table alternatives for exact values. Do not connect discontinuous or missing intervals. Horizontal connectors in time examples join discrete period-start marks for reading only. |
| Frontier | x = CVaR of daily loss in £ thousands, increasing risk to the right. y = mean daily revenue in £ thousands. Efficient points have a solid stroke, dominated candidates a broken one, selected policy an outlined circle. CVaR may be negative. Four equally weighted paths place the entire 5% tail inside one atom, so this fixture has no empirical tail precision. Show scenario count, realised-tail count and paired uncertainty on qualified downstream comparisons. |
| Identity and evidence | Pin a written evidence class to the workspace and export it with charts. Distinguish **observed source sample**, **qualified historical replay**, **constructed fixture**, **synthetic stress** and any separately authorised **live prediction**. Scope, as-of timestamp, run ID and freshness accompany eligible data. Empty charts must never switch to fixtures. Loading, stale and excluded data keep their labels when screens change. |
| Accessibility and motion | Implementation target is a 2 px teal focus outline plus 2 px visible offset, inverted light outline on the dark panel, and descriptive names for all controls. Tab order follows source context → chart/table → controls → evidence. Left/right chooses periods, Home/End chooses first/last and Escape closes menus. Provide announced results with units and shared path ID. Keep focus at the originating control on a failed request. Crossfade changing marks for 120–180 ms after a committed selection. Under reduced motion render directly to the new state. Verify 320 px layout, 200% zoom, keyboard and screen readers on the implemented browser UI. |

### Exceptions and recovery

[Open the six rendered exception specimens](mockups/b-exceptions.svg). They specify disabled/available actions. The static plates have no network or state transition behavior.

| Trigger | Workspace behavior | Recovery |
|---|---|---|
| Manifest loading | Keep date and evidence class visible. Mark the pane busy. Gate derived values and remove old selection highlights. | Cancel or finish the manifest request. |
| Upstream release changed | Show original revision/time and an archival label, retaining the reproducible prior snapshot. | Inspect revisions and choose a separately qualified run. |
| Empty eligible date | Show exclusion reason and available-date list. Withhold preview and frontier. | Choose an eligible date. |
| Infeasible constraints | Show the failed constraint/units and the feasible set size of zero. Withhold the new decision. | Review the allowed constraint and rerun the registered choice. |
| Missing/corrupt artifact | Show expected and received identifiers or hash mismatch where available. Withhold affected results and keep unaffected context. | Retry the verified artifact or open the manifest. |
| Unknown historical availability | Display issue and availability separately, with unknown release explicitly marked. Exclude the feature or affected day under the frozen policy. | Inspect source evidence and exclusion reason. |

## Fixture definition and independent numerical check

`visual-fixture.v1` consists of four deterministic, equally weighted *constructed* day paths. There are 48 UTC half-hours on the illustrated winter day. With zero-based period index $t$, define $u_t=2\pi t/48$, $d_t=3\sin u_t-1.5\cos(2u_t)$ and $e_t=12\sin(u_t+0.6)$. The common fixture contract basis is $B_t=20+d_t$ MWh. It stands in for the decision-time provider basis in the proposed workflow. For each row below $G_{jt}=g_j+a_jd_t$ MWh and $P_{jt}=p_j+b_je_t$ £/MWh.

| Path | $g_j$ | $a_j$ | $p_j$ | $b_j$ |
|---|---:|---:|---:|---:|
| A | 8 | .35 | 160 | .80 |
| B | 18 | .90 | 55 | .50 |
| C | 22 | 1.10 | 5 | .55 |
| D | 28 | 1.40 | −20 | .65 |

Quantiles use the left-continuous inverse CDF $\inf\{x:F(x)\ge q\}$. With four atoms the P10–P90 envelope spans all four paths. Its label specifies quantile endpoints. The four jumps on Forecast make the discretisation visible. The fixture does not estimate real interval coverage.

For each of 101 candidate hedge ratios $h=0,.01,\ldots,1$, $C_t=hB_t$ and daily revenue $R_j=\sum_t[70C_t+P_{jt}(G_{jt}-C_t)]$. The selected policy maximises $E[R]-.25\operatorname{CVaR}_{.95}(-R)$. With this fixture the loss CVaR equals $-\min_j R_j$. A separate check uses the orthogonality identities $\overline{d}=\overline e=0$, $\overline{de}=18\cos(0.6)$ to compute the sums in closed form. The resulting fixture values are $h=.51$, mean daily revenue **£31,804.924318** and loss CVaR **−£17,284.724484**. The worst day still earns positive illustrative revenue. At SP25, $G_A=7.475$, $C=9.435$ MWh and $P_A=154.579432$ £/MWh give imbalance cashflow **−£302.975687**. Each period’s cashflow and each day’s risk metrics use unrounded inputs. Render unit values to one decimal with half-up rounding and whole-£ totals to the nearest pound. These examples cannot support model or market claims.

## Demo storyboard

| Beat | Visible action | Point a reviewer can verify |
|---|---|---|
| 0–5 s | Set delivery day, point to the cutoff, scale and £70 assumption. | A historical wind-contract decision is being reconstructed. The evidence class is continuously visible. |
| 5–11 s | Keep SP25 selected while moving from the band to its four-step CDF. | The median alone hides possible low-wind delivery. Both views use the same period and units. |
| 11–18 s | Trace path A across both axes. Reveal delivered MWh, contract MWh and the negative cashflow. | Low output and a high imbalance price interact within one path. |
| 18–25 s | Change risk preference, read the corresponding policy, then compare the marked point with dominated alternatives. | Financial outcomes depend on the assumed contract price, joint paths and preference. |
| 25–32 s | Open Benchmarks, then Evidence, showing either a qualified result with common-day counts or the real absence of results. | The reviewer can identify the data revision and cutoff or explain why the engine withholds a claim. |

The Phase 5 demo will need an eligible real case, a documented counterexample (including negative price if available) and an unfamiliar date. Record actual replay once a qualified artifact exists. A real date that fails eligibility gets the explicit empty state.

## Verification performed

Rendered every self-contained SVG through Qt 6.11.0 offscreen at its encoded size. Inspected raster contact sheets of both directions, all six desktop and six narrow workflow plates, and the separate exception sheet. Opened revised scenario plates at native size. During review the forecast received its own empirical CDF, the frontier scale was widened to contain every candidate, scenario panels gained vertical space, the negative-price path remained visible, and secondary line contrast was increased. The independent visual check confirmed 14 nonblank renders, exactly 666 text elements, zero text boxes outside their canvas and zero same-baseline text overlaps. All three selected typefaces resolved on the review Mac. Each plate contains a description and the exact fixture legend. Benchmarks has four *Unscored* values in each viewport. Static geometry and raster inspection do not certify browser interaction, assistive-technology behavior or human usability.

Exact repeatable check run from the repository root on the review machine (PySide6 already available). On another machine select an existing Python with PySide6 and the named fonts. Browser users can inspect the linked vector plates directly.

```sh
QT_QPA_PLATFORM=offscreen /opt/anaconda3/bin/python docs/blueprint/mockups/verify-exports.py --out /tmp/isobar-phase1-review
```

```text
Qt 6.11.0 unavailable typefaces []
14 exports rendered, 666 text elements pass canvas and same-baseline checks.
Closed-form fixture: h=0.51, E[R]=31804.924318, CVaR=-17284.724484, SP25 imbalance cashflow=-302.975687.
```

Initial renderer probes encountered `sips: Cannot extract image from file` (exit 13) and local Chromium failed to launch through Playwright. The independent offline Qt SVG renderer completed all final exports; no installation or paid media generation was required. Desktop and narrow behavior remains a proposed interaction specification until the application is built and tested.
