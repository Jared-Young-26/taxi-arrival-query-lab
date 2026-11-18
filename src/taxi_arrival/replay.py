"""Clock-driven replay of issued forecasts and observed completions."""
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter_ns

from .store import ArrivalStore, utc_microseconds


@dataclass(frozen=True)
class TickWrites:
    forecast_versions: int
    retired_journeys: int
    sqlite_row_changes: int
    update_commit_ns: int


class ReplayClock:
    """Retain latest observed issues and the subset published to SQLite."""

    def __init__(self, store: ArrivalStore):
        self.store = store
        self.now = None
        self.latest = {}
        self.published = {}
        self.completed = set()

    def advance(self, now: datetime, issued=(), completed_ids=(), *, refresh="incremental"):
        """Apply events observed by now, then refresh and retire in one tick."""
        utc_microseconds(now)
        if self.now is not None and now < self.now:
            raise ValueError("Replay clock cannot go backwards")
        if refresh not in {"bulk", "incremental", "defer"}:
            raise ValueError("Unknown refresh mode")
        completed = set(completed_ids)
        latest = self.latest.copy()
        for forecast in issued:
            if forecast.issued_at_utc > now:
                raise ValueError("Cannot apply a forecast before issuance")
            if forecast.trip_id in self.completed or forecast.trip_id in completed or forecast.deadline_at_utc <= now:
                continue
            old = latest.get(forecast.trip_id)
            if old is not None and old.deadline_at_utc != forecast.deadline_at_utc:
                raise ValueError("A replay journey must retain its original deadline")
            if old is None or forecast.issued_at_utc > old.issued_at_utc:
                latest[forecast.trip_id] = forecast
            elif forecast.issued_at_utc == old.issued_at_utc and forecast != old:
                raise ValueError("Conflicting forecasts at the same issue time")

        latest = {trip: f for trip, f in latest.items() if trip not in completed and f.deadline_at_utc > now}
        retired = sorted(self.published.keys() - latest.keys())
        updates = []
        if refresh != "defer":
            updates = [f for trip, f in latest.items() if refresh == "bulk" or self.published.get(trip) != f]
        before = self.store.connection.total_changes
        elapsed = 0
        if updates or retired:
            started = perf_counter_ns()
            self.store.apply_tick(updates, retired)
            elapsed = perf_counter_ns() - started
        for trip in retired:
            del self.published[trip]
        self.published.update((f.trip_id, f) for f in updates)
        self.completed.update(completed)
        self.latest = latest
        self.now = now
        return TickWrites(len(updates), len(retired), self.store.connection.total_changes - before, elapsed)

    def query(self, *args, **kwargs):
        if self.now is None:
            raise ValueError("Advance the replay clock before querying")
        return self.store.query_at(self.now, *args, **kwargs)
