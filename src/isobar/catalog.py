"""Index exact provider versions and reject unresolved as-of selections."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
import re

from .sources import Record


def digest_ref(s):
    return isinstance(s, str) and bool(re.fullmatch(r"[0-9a-f]{64}", s))


@dataclass(frozen=True)
class History:
    """Audited archive evidence specific to a source, variable, delivery and time span.

    The interval must cover the original publication and the requested as-of instant.
    An adjudicated evidence object attests complete history, including withdrawals.
    """

    start: datetime
    through: datetime
    proof_sha: str


@dataclass(frozen=True)
class Release:
    """A version-specific release or a contemporaneous upper bound."""

    at: datetime
    proof_sha: str


@dataclass(frozen=True)
class Scope:
    first: date
    last: date
    populations: tuple[str, str, str]  # forecast, capacity, metered wind
    evidence_sha: str

    def covers(self, day, populations):
        return (
            self.first <= day <= self.last
            and self.populations == populations
            and digest_ref(self.evidence_sha)
        )


@dataclass
class Selection:
    record: Record | None = None
    available: datetime | None = None
    reasons: set = field(default_factory=set)
    audit: list = field(default_factory=list)
    parents: tuple = ()


class Catalogue:
    def __init__(self):
        self.entries = defaultdict(list)
        self.histories = {}
        self.releases = {}

    def add(self, rec):
        if not digest_ref(rec.raw_sha):
            raise ValueError("missing byte lineage")
        self.entries[rec.source, rec.variable, rec.delivery].append(rec)

    def select(self, source, var, t, by, *, snapshot):
        records = self.entries.get((source, var, t), ())
        out = Selection()
        history = self.histories.get((source, var, t))
        if not records:
            out.reasons.add("missing_record")
        if (
            not history
            or not digest_ref(history.proof_sha)
            or not history.start <= by <= history.through <= snapshot
        ):
            out.reasons.add("unproved_version_history")
        if by > snapshot:
            out.reasons.add("immature_vintage")
        eligible = []
        for r in records:
            key = (source, var, t, r.vintage_id, r.raw_sha)
            external = self.releases.get(key)
            available = r.release if r.release_basis == "provider_publishTime" else None
            proof = r.raw_sha
            if external and digest_ref(external.proof_sha):
                if available is None or external.at < available:
                    available, proof = external.at, external.proof_sha
            why = None
            if r.issue_literal is not None and r.issue_utc is None:
                why = "ambiguous_issue_timezone"
                if available is None:
                    out.reasons.add("unknown_release")
            elif r.retrieved > snapshot:
                why = "retrieval_after_snapshot"
            elif available is None:
                why = "unknown_release"
            elif available > by:
                why = "late_release"
            elif (r.revision and r.revision > available) or (
                r.issue_utc and r.issue_utc > available
            ):
                why = "version_created_after_release"
            elif var in ("A", "P") and available < t + HALF_HOUR:
                why = "target_published_before_delivery_end"
            elif history and available < history.start:
                why = "history_start_after_release"
            if why:
                out.audit.append((r.raw_sha, r.vintage_id, why))
                # Unknown-order revisions cannot be silently skipped in favour of another.
                if why != "late_release":
                    out.reasons.add(why)
                continue
            eligible.append((available, r, proof))
        if not eligible:
            out.reasons.add("no_eligible_version")
            return out
        # A contemporaneous capture is an availability upper bound. Two such
        # bounds do not establish provider revision order. Demand a known
        # release/order for every distinguishable competing version.
        if len({e[1].vintage_id for e in eligible}) > 1 and any(
            e[1].release_basis != "provider_publishTime" or e[1].release != e[0]
            for e in eligible
        ):
            out.reasons.add("unknown_revision_order")
        last = max(e[0] for e in eligible)
        winners = [e for e in eligible if e[0] == last]
        values = {
            (r.value, r.units, r.population, r.issue_literal, r.revision)
            for _, r, _ in winners
        }
        if len(values) != 1:
            out.reasons.add("conflicting_equal_order_versions")
        if not out.reasons:
            out.record = min(
                (r for _, r, _ in winners), key=lambda r: (r.vintage_id, r.raw_sha)
            )
            out.available = last
            out.parents = tuple(
                sorted(
                    {history.proof_sha}
                    | {p for _, r, q in winners for p in (q, r.raw_sha)}
                )
            )
        return out


HALF_HOUR = timedelta(minutes=30)


def normalize(f, q, a):
    if q <= 0 or not 0 <= f <= q or not 0 <= a <= q:
        raise ValueError("physical_bound_violation")
    return Decimal(50) * f / q, Decimal(50) * a / q
