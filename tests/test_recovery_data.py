"""Constructed source messages for adapters. Each test stays offline."""

import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from isobar.acquire import sha
from isobar.calendar import STEP, cutoff, slots
from isobar import recovery_acquire as a
from isobar import recovery_data as d


class SourceAdapters(unittest.TestCase):
    day = date(2024, 10, 27)

    def setUp(self):
        self.key = slots(self.day)[0]
        self.origin = cutoff(self.day)

    def row(self, source, **overrides):
        if source == "WINDFOR":
            r = dict(
                dataset=source,
                startTime=a.stamp(self.key),
                publishTime=a.stamp(self.origin),
                generation=24000,
            )
        else:
            r = dict(
                startTime=a.stamp(self.key),
                settlementDate=str(self.day),
                settlementPeriod=1,
            )
            if source == "FUELHH":
                r.update(
                    dataset=source,
                    fuelType="WIND",
                    generation=24400,
                    publishTime=a.stamp(self.key + STEP),
                )
            else:
                r.update(
                    systemBuyPrice=-2.51,
                    systemSellPrice=-2.51,
                    createdDateTime=a.stamp(self.key + 3 * STEP),
                )
        return dict(r, **overrides)

    def packet(self, src, rows):
        data = json.dumps({"metadata": {"datasets": [src]}, "data": rows}).encode()
        return dict(
            request=a.req(src, self.day, self.day),
            retrieved_utc="2026-12-01T12:00:00Z",
            rows=len(rows),
            sha256=sha(data),
        ), data

    def choose(self, src, rows):
        return d.select(self.day, src, self.packet(src, rows))

    def test_unordered_versions_and_late_forecast(self):
        s = "WINDFOR"
        first = self.row(s, publishTime=a.stamp(self.origin - 2 * STEP), generation=101)
        latest = self.row(s)
        late = self.row(s, publishTime=a.stamp(self.origin + STEP), generation=0)
        for sequence in ([latest, first, late], [late, first, latest, latest]):
            selected, diag = self.choose(s, sequence)
            self.assertEqual(selected[self.key].value, 24000)
            self.assertEqual(diag["after_decision"], 1)

    def test_no_fallback_for_unknown_or_conflicting_winner(self):
        for s, field in (
            ("WINDFOR", "publishTime"),
            ("FUELHH", "publishTime"),
            ("DISEBSP", "createdDateTime"),
        ):
            with self.subTest(s=s):
                first = self.row(s)
                other = dict(first, **{field: None})
                self.assertFalse(self.choose(s, [first, other])[0])
                self.assertFalse(
                    self.choose(s, [first, dict(first, extra="conflict")])[0]
                )
                self.assertFalse(
                    self.choose(s, [self.row(s, **{field: "2029-01-01T00:00:00Z"})])[0]
                )

    def test_identity_price_and_units(self):
        s = "FUELHH"
        for fields in (
            dict(fuelType="GAS"),
            dict(settlementPeriod=2),
            dict(settlementDate="2024-10-26"),
        ):
            with self.assertRaises(ValueError):
                self.choose(s, [self.row(s, **fields)])
        for bad in (-1, None, float("nan"), float("inf")):
            self.assertFalse(self.choose(s, [self.row(s, generation=bad)])[0])
        x = self.choose(s, [self.row(s)])[0][self.key]
        self.assertEqual(d.energy(x.value), 61)
        s = "DISEBSP"
        self.assertEqual(self.choose(s, [self.row(s)])[0][self.key].value, -2.51)
        self.assertFalse(self.choose(s, [self.row(s, systemSellPrice=0)])[0])

    def test_exact_dst_pair_and_sealed_mask(self):
        for day in (date(2024, 1, 1), date(2024, 3, 31), date(2024, 10, 27)):
            keys = slots(day)
            self.assertEqual(
                tuple(
                    k for h in keys[::2] for k in d.paired_slots(day, h, h + 2 * STEP)
                ),
                keys,
            )
            with self.assertRaises(ValueError):
                d.paired_slots(day, keys[0], None)
            with self.assertRaises(ValueError):
                d.paired_slots(day, keys[1], keys[3])
        native = {s: self.choose(s, [self.row(s)])[0] for s in a.SOURCES}
        self.assertEqual(d.projected_day(self.day, native, {}).eligible_utc, ())
        self.assertEqual(
            d.projected_day(
                self.day, native, {self.key: self.key + 2 * STEP}
            ).eligible_utc,
            (self.key,),
        )
        with self.assertRaises(ValueError):
            d.projected_day(self.day, native, {}, "test")

    def test_interval_register_requires_review_and_effective_dates(self):
        signals = {self.key: object()}
        rule = {
            "first": "2024-10-26",
            "last": "2024-10-27",
            "dataset": "WINDFOR",
            "meaning": "applies_from_start_through_two_settlement_periods",
            "provider_document_url": "fixture reference",
            "provider_document_section": "fixture section",
        }
        self.assertEqual(
            d.supported_hours(self.day, signals, [rule]),
            {self.key: self.key + 2 * STEP},
        )
        self.assertFalse(
            d.supported_hours(self.day + timedelta(days=1), signals, [rule])
        )
        with self.assertRaises(ValueError):
            d.supported_hours(self.day, signals, [rule, rule])
        with self.assertRaises(ValueError):
            d.supported_hours(self.day, signals, [dict(rule, meaning="hourly cadence")])
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "policy.json"
            p.write_text(json.dumps({"reviewed_hourly_support": [rule]}))
            with self.assertRaisesRegex(ValueError, "unreviewed"):
                d.preflight_audit(Path(directory), p)

    def test_immutable_receipt_plan_and_bulk_barrier(self):
        specs = a.plan(True)
        self.assertEqual(len({r["id"] for r in specs}), len(specs))
        for src in a.SOURCES:
            scheduled = set()
            for r in specs:
                if r["source"] != src:
                    continue
                left, right = map(date.fromisoformat, (r["first"], r["last"]))
                scheduled.update(
                    left + timedelta(days=n) for n in range((right - left).days + 1)
                )
            self.assertEqual(len(scheduled), 1059)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = "DISEBSP"
            r = a.req(src, self.day, self.day)
            _, body = self.packet(src, [self.row(src)])
            a.save(root, r, body, self.key + 3 * STEP, "http_body")
            with patch("isobar.recovery_acquire.build_opener") as transport:
                a.download(root, [r], 1800)
                transport.return_value.open.assert_not_called()
            p = root / "objects" / sha(body)
            p.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                a.reopen(root, r)
            with (
                patch("sys.argv", ["run", "bulk", "--store", directory]),
                patch("isobar.recovery_acquire.download") as go,
            ):
                with self.assertRaisesRegex(SystemExit, "BLOCKED"):
                    a.main()
                go.assert_not_called()
