# ISOBAR · Great Britain wind contracting study

Would a wind producer have earned higher risk-adjusted gross revenue by using a neural forecast to decide how much electricity to sell a day ahead? ISOBAR tested that question on a hypothetical share of national wind generation. The conventional WINDFOR residual forecast remains the reference.

On the frozen historical holdout, the neural policy's estimated advantage was **£874.83 per delivery day**. The paired 95% interval ran from **−£1,691.58 to +£3,092.18**. Both a disadvantage and an advantage are consistent with the evidence. [Research report](docs/phase-6/REPORT.md) · [Independent Phase 4 result](docs/phase-4/independent-score.json)

## Open the Decision Journal

Download the standalone HTML and open it in a browser. The six screens work offline. Select a bundled day, change the manual hedge, then open Benchmarks to compare the five frozen policies. The manual choice changes the simulated trade-off. The registered policy and historical benchmark stay fixed. External evidence links open the pinned research revision on GitHub.

[Download the public Decision Journal](https://raw.githubusercontent.com/Zitang123/Isobar/9b133f6392dac197ba6e6e524e565f1d772b3c79/docs/phase-5/preview/Decision-Journal.html) · [Watch the recorded browser walkthrough](docs/phase-5/qualification/walkthrough.webm) · [Public file inventory](docs/phase-5/preview/inventory.json)

## Reproduce the publication candidate

Use Python 3.13 with venv, Git and OpenSSH with `ssh-keygen -Y verify`. From a new checkout, run the commands below. They use the public repository and a temporary build directory. The final browser check also needs a network connection to open the pinned GitHub sources.

```sh
git clone --single-branch --branch zitang/phase-6-publication https://github.com/Zitang123/Isobar.git isobar-publication
cd isobar-publication
out=$(mktemp -d)
python3.13 -m venv "$out/venv"
. "$out/venv/bin/activate"
python -m pip install numpy==2.3.4 scipy==1.17.1 playwright==1.59.0
sh docs/phase-6/verify-public.sh "$out/build"
python -m playwright install --with-deps chromium
python docs/phase-5/qualification/evidence_links.py --public-html "$out/build/Decision-Journal.html"
```

The verification script runs the tests, verifies the signed research evidence and public export, and compares the rebuilt HTML, inventory and ZIP contents to the reviewed artifacts. To build just the demo from the repository root, run the following command.

```sh
out=$(mktemp -d)
python3 docs/phase-5/package.py package --output "$out"
```

The ZIP stays local. Its reviewed SHA-256 is `941886897aad45a06a054249ebfd6fbf5504abe37321545898ddd6e7a699e3a7`. Open `Decision-Journal.html` in the output directory. Publication reuses frozen outputs. The holdout has already been consumed.

[Settlement assumptions](docs/PHASE-0.md) · [Roadmap](docs/ROADMAP.md) · [Design](docs/DESIGN.md) · [Publication qualification](docs/phase-6/QUALIFICATION.md) · [Phase 5 qualification](docs/phase-5/HANDOVER.md)

Contains BMRS data © Elexon Limited copyright and database right 2026.
