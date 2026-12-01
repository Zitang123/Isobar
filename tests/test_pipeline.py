"""Entirely synthetic boundary fixtures. No public or private market targets required."""

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from isobar.acquire import acquire, capture, encode, reopen, sha, validate_request
from isobar.calendar import LONDON, cutoff, maturity, slots
from isobar.catalog import Catalogue, History, Scope, normalize
from isobar.cli import validate
from isobar.features import (
    Lag,
    build_lag_bank,
    day_projection,
    evaluate_day,
    matching_lag,
)
from isobar.sources import Record, decode

D = date(2024, 10, 27)
T = slots(D)[0]
ORIGIN = cutoff(D)
M = maturity(D)
S = M + timedelta(days=4)
REF = "a" * 64
DAY = timedelta(days=1)
PLAN = json.loads(Path("docs/phase-2/preflight-requests.json").read_bytes())
SCOPE = Scope(D - 15 * DAY, D, ("F", "Q", "A"), REF)


def rec(v, t=T, value=2):
    source = {"F": "forecast", "Q": "forecast", "A": "wind", "P": "price"}[v]
    day = t.astimezone(LONDON).date()
    at = cutoff(day) - timedelta(hours=1) if v in ("F", "Q") else t + timedelta(hours=1)
    return Record(
        v,
        source,
        t,
        day,
        slots(day).index(t) + 1,
        t.astimezone(LONDON).fold,
        Decimal(value),
        "GBP/MWh" if v == "P" else "MW",
        None,
        None,
        at,
        None,
        S,
        "1",
        REF,
        v,
        "provider_publishTime",
    )


def add(cat, row):
    cat.add(row)
    cat.histories[row.source, row.variable, row.delivery] = History(
        ORIGIN - 40 * DAY, S, REF
    )


class TestAcquire(unittest.TestCase):
    def test_plan_disallows_hidden_targets_or_broad_ranges(self):
        for x in PLAN["requests"].values():
            validate_request(x, PLAN["exposed_dates"])
        price = PLAN["requests"]["price"]
        for item in (
            dict(price, date="2025-05-01"),
            dict(price, url=price["url"] + "?from=0"),
            dict(price, url=price["url"].replace("data.elexon", "outside.elexon")),
        ):
            with self.assertRaises(ValueError):
                validate_request(item, PLAN["exposed_dates"])

    def test_resume_and_changed_bytes(self):
        calls = []

        def fixture(url):
            calls.append(url)
            return 200, {"Content-Type": "application/json"}, b'{"data":[]}'

        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(2):
                self.assertEqual(
                    acquire(tmp, "snap", PLAN, ["windfor"], fetch=fixture)["completed"],
                    ["windfor"],
                )
            self.assertEqual(len(calls), 1)
            spec = PLAN["requests"]["windfor"]
            e, _ = reopen(tmp, "snap", "windfor", spec)
            with self.assertRaisesRegex(ValueError, "conflict"):
                capture(
                    tmp,
                    "snap",
                    "windfor",
                    spec,
                    b'{"data":[1]}',
                    retrieved=S.isoformat(),
                    kind="browser_download",
                )
            (Path(tmp) / "objects" / e["body_sha256"]).write_bytes(b"tamper")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                reopen(tmp, "snap", "windfor", spec)

    def test_bounded_retry_and_failed_checkpoint(self):
        def fail(url):
            raise TimeoutError("fixture failure")

        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(3):
                self.assertIn(
                    "failure",
                    acquire(tmp, "r", PLAN, ["price"], fetch=fail)["failures"]["price"],
                )
            self.assertIn(
                "exhausted",
                acquire(tmp, "r", PLAN, ["price"], fetch=fail)["failures"]["price"],
            )
            self.assertEqual(len(list(Path(tmp).rglob("*-failure.json"))), 3)

    def test_decode_price_aliases_negative_missing_and_clock_conflict(self):
        def parse(a, b, sp=1):
            payload = encode(
                {
                    "data": [
                        dict(
                            startTime=T.isoformat(),
                            settlementDate=str(D),
                            settlementPeriod=sp,
                            createdDateTime=M.isoformat(),
                            systemBuyPrice=a,
                            systemSellPrice=b,
                        )
                    ]
                }
            )
            return list(
                decode(
                    {"dataset": "price"},
                    {"body_sha256": sha(payload), "retrieved_utc": S.isoformat()},
                    payload,
                )
            )[0]

        _, r, e = parse(-12, -12)
        self.assertFalse(e)
        self.assertEqual(
            (r[0].value, r[0].release, r[0].revision), (Decimal(-12), None, M)
        )
        for values in ((4, 5), (None, None), (0, 0, 2)):
            self.assertTrue(parse(*values)[2])

    def test_freeze_denies_before_reading_any_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            freeze = Path(tmp) / "freeze.json"
            freeze.write_text('{"state":"INCOMPLETE_NO_FIT"}')
            with patch(
                "isobar.cli.verified_json",
                side_effect=AssertionError("unexpected target read"),
            ):
                with self.assertRaisesRegex(ValueError, "permit"):
                    validate(freeze, "0" * 64, Path(tmp) / "absent", tmp)


class TestVintage(unittest.TestCase):
    def test_duplicate_and_conflict(self):
        c = Catalogue()
        r = rec("A")
        add(c, r)
        add(c, replace(r, raw_sha="f" * 64))
        out = c.select("wind", "A", T, M, snapshot=S)
        self.assertEqual(set(out.parents), {REF, "f" * 64})
        add(c, replace(r, value=Decimal(9), raw_sha="b" * 64))
        self.assertIn(
            "conflicting_equal_order_versions",
            c.select("wind", "A", T, M, snapshot=S).reasons,
        )

    def test_eligible_latest_revision_late_unknown_and_immature(self):
        c = Catalogue()
        initial = rec("P", value=-3)
        for i, when in enumerate([initial.release, M, M + DAY]):
            add(
                c,
                replace(initial, release=when, value=Decimal(i - 7), vintage_id=str(i)),
            )
        out = c.select("price", "P", T, M, snapshot=S)
        self.assertEqual(out.record.value, -6)
        self.assertIn("late_release", [v[2] for v in out.audit])
        c.histories[("price", "P", T)] = History(ORIGIN - 5 * DAY, M - DAY, REF)
        self.assertIn(
            "unproved_version_history", c.select("price", "P", T, M, snapshot=S).reasons
        )
        self.assertIn(
            "immature_vintage", c.select("price", "P", T, M, snapshot=ORIGIN).reasons
        )
        r = replace(rec("F"), release=None, revision=ORIGIN - DAY)
        add(c, r)
        self.assertIn(
            "unknown_release", c.select("forecast", "F", T, ORIGIN, snapshot=S).reasons
        )

    def test_bounds_no_observation_clipping(self):
        self.assertEqual(normalize(3, 5, 1), (30, 10))
        for values in ((0, 0, 0), (-1, 5, 2), (4, 5, 6), (6, 5, 1)):
            with self.assertRaisesRegex(ValueError, "bound"):
                normalize(*values)

    def test_integrated_day_dst_negative_prices_scopes_and_partial_keys(self):
        cat = Catalogue()
        for d in (D - 2 * DAY, D):
            for t in slots(d):
                for v, value in (("F", 50), ("Q", 100), ("A", 20), ("P", -3)):
                    add(cat, rec(v, t, value))
        bank = build_lag_bank(cat, [SCOPE], D, S)
        mask, data, reject, _ = evaluate_day(D, cat, [SCOPE], S, bank)
        self.assertEqual((len(mask.eligible_utc), reject), (50, {}))
        self.assertFalse(any("target" in key for key in mask.record()))
        self.assertEqual(day_projection(D, "fit", data)["targets"], [[10, -3]] * 50)
        with self.assertRaisesRegex(ValueError, "forbids"):
            day_projection(D, "test", data)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            day_projection(D, "fit", data[1:])
        mask, _, reject, _ = evaluate_day(
            D, cat, [replace(SCOPE, last=D - DAY)], S, bank
        )
        self.assertEqual(len(mask.eligible_utc), 0)
        self.assertEqual(reject["incompatible_population"], 50)
        del cat.entries[("price", "P", T)]
        mask, _, _, _ = evaluate_day(D, cat, [SCOPE], S, bank)
        self.assertEqual(len(mask.eligible_utc), 49)

    def test_lag_fold_and_asof_excludes_later_publication(self):
        t = next(t for t in slots(D) if t.astimezone(LONDON).fold)
        local = t.astimezone(LONDON)
        previous = (local - 2 * DAY).astimezone(T.tzinfo)
        good = Lag(
            "P", previous, previous + timedelta(hours=1), Decimal(-3), (REF,), True
        )
        bad = replace(good, delivery=previous + DAY, available=ORIGIN + DAY, value=999)
        self.assertEqual(matching_lag([good, bad], t, ORIGIN, "P"), good)
        with self.assertRaisesRegex(ValueError, "missing"):
            matching_lag([bad], t, ORIGIN, "P")
