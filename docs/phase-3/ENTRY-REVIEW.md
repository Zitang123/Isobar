# Independent computational review for Phase 3 entry

**Approved for validation and independent reproduction.** The reviewer verified the qualified v1.2 snapshot, conventional permit and real baseline reproduction, then signed the fixed neural experiment at 10:36:32 UTC on 2 December 2026. The CEO authorised the work. This receipt records a computational review. The CTO's release decision follows the results. [Signed entry](entry.json) · [Detached signature](entry.json.sig) · [Frozen execution protocol](protocol.json)

| Gate | Result |
|---|---|
| Conventional reproduction | The reviewer independently rehashed 189 artifacts on a third isolated London VM. Its canonical digest map, validation file and aggregate report matched the primary run. [Reproduction record](../january-qualification/2026-12-02/reproduction.json) |
| Model input | The conventional permit and all three stage hashes matched. Fit, calibration and validation had 376, 180 and 90 days. The 365-day blind test produced zero model-side rows. [Archive audit](../january-qualification/2026-12-02/AUDIT.md) |
| Score checks | Marginal reconstruction covered seven probabilities, joint-path reconstruction covered both baseline methods, and independent score identities covered 8,640 model/half-hour pairs. The reviewer additionally checked 36 combinations of the two offset strata against the combined metrics. [Baseline results](../january-qualification/2026-12-02/baseline-validation.json) |
| Calibration limits | Nominal 90% energy coverage reached 84.44% for the wind residual reference and 83.22% for seasonal. Both triggered the registered warning. Both price references reached 92.01%. Validation covers summer and early autumn 2025. |
| Neural support and prespecification | The v1.1 successor registered an uncapped positive lognormal component and an atom at zero for generation, plus a Student-t price distribution with four degrees of freedom. These laws preserve the pro-rata wind and signed price targets. The v1.2 hour-start mapping supplies the input at both registered offsets. The execution addendum records which decisions followed baseline access. [Registered neural design](../phase-2r/protocol.json) |
| Scope of permit | One fixed network, one independent deterministic reproduction, the three signed stage projections, £0 spend, pinned code and passing numerical fixtures before historical fitting. The final test stays sealed. The entry gives no inference about neural performance. |

From the checkout root, these commands verify the separately scoped signature. The externally pinned review key file has SHA-256 `3405c4c55712bdd599b76eb89a2bc1ef37280440a98dcf934b17ec1c916df0d3`. The entry SHA-256 is `e531bb13daafadd74d76dafb62aad72fdbf323940eed9baef6261df7d2ce2bda`.

~~~sh
shasum -a 256 docs/january-qualification/2026-12-02/allowed-signers docs/phase-3/entry.json
ssh-keygen -Y verify -f docs/january-qualification/2026-12-02/allowed-signers \
  -I isobar-january-computational-reviewer -n isobar.phase3.validation \
  -s docs/phase-3/entry.json.sig < docs/phase-3/entry.json
~~~

**CEO Action** — None required.
