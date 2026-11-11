"""Tennis court booking domain: data models, dummy data and booking rules.

This module has no MCP dependencies so the rules can be unit-tested directly.
All state is held in memory and resets when the process restarts.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Callable
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------------------
# Rule configuration
# ---------------------------------------------------------------------------

SLOT_MINUTES = 60
MAX_ADVANCE_DAYS = 14  # rule 4
MAX_HOURS_PER_USER_PER_DAY = 2  # rule 6
MAX_ACTIVE_BOOKINGS_PER_USER = 4  # rule 7
MAX_CONSECUTIVE_SLOTS = 2  # rule 9
CANCELLATION_CUTOFF_HOURS = 2  # rule 11
UNLIT_COURT_LAST_END_HOUR = 19  # rule 12: unlit outdoor courts must finish by 19:00
PEAK_WEEKDAY_HOURS = range(17, 21)  # rule 14: Mon-Fri slots starting 17:00-20:00
CURRENCY = "GBP"


class BookingError(ValueError):
    """Raised when a request breaks a booking rule. The message is user-facing."""


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OpeningHours:
    open_hour: int  # first slot starts at this hour
    close_hour: int  # last slot must end by this hour


@dataclass(frozen=True)
class Location:
    id: str
    name: str
    address: str
    timezone: str
    # weekday (0=Mon .. 6=Sun) -> hours; a missing weekday means closed that day
    hours: dict[int, OpeningHours]
    closed_dates: frozenset[date]
    off_peak_price: float
    peak_price: float

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def hours_on(self, day: date) -> OpeningHours | None:
        if day in self.closed_dates:
            return None
        return self.hours.get(day.weekday())


@dataclass(frozen=True)
class Maintenance:
    day: date
    start_hour: int
    end_hour: int
    reason: str


@dataclass(frozen=True)
class Court:
    id: str
    location_id: str
    name: str
    surface: str  # hard | clay | grass
    indoor: bool
    has_lights: bool
    maintenance: tuple[Maintenance, ...] = ()


@dataclass
class Booking:
    id: str
    court_id: str
    location_id: str
    user_id: str
    day: date
    start_hour: int
    price: float
    created_at: datetime
    status: str = "confirmed"  # confirmed | cancelled

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.day.isoformat()
        del d["day"]
        d["end_hour"] = self.start_hour + 1
        d["slot"] = f"{self.start_hour:02d}:00-{self.start_hour + 1:02d}:00"
        d["currency"] = CURRENCY
        d["created_at"] = self.created_at.isoformat(timespec="seconds")
        return d


# ---------------------------------------------------------------------------
# Booking service
# ---------------------------------------------------------------------------


class BookingService:
    def __init__(
        self,
        locations: list[Location],
        courts: list[Court],
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.locations = {loc.id: loc for loc in locations}
        self.courts = {c.id: c for c in courts}
        self.bookings: dict[str, Booking] = {}
        # `now` must return a timezone-aware datetime; injectable for tests.
        self._now = now or (lambda: datetime.now(ZoneInfo("UTC")))
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    # ---- helpers ---------------------------------------------------------

    def _location(self, location_id: str) -> Location:
        loc = self.locations.get(location_id)
        if loc is None:
            raise BookingError(
                f"Unknown location '{location_id}'. Valid ids: {', '.join(self.locations)}."
            )
        return loc

    def _court(self, court_id: str) -> Court:
        court = self.courts.get(court_id)
        if court is None:
            raise BookingError(f"Unknown court '{court_id}'.")
        return court

    def local_now(self, loc: Location) -> datetime:
        return self._now().astimezone(loc.tz)

    def _slot_start(self, loc: Location, day: date, hour: int) -> datetime:
        return datetime(day.year, day.month, day.day, hour, tzinfo=loc.tz)

    def price_for(self, loc: Location, day: date, hour: int) -> float:
        is_peak = day.weekday() < 5 and hour in PEAK_WEEKDAY_HOURS
        return loc.peak_price if is_peak else loc.off_peak_price

    def _active(self) -> list[Booking]:
        return [b for b in self.bookings.values() if b.status == "confirmed"]

    def _court_booked(self, court_id: str, day: date, hour: int) -> bool:
        return any(
            b.court_id == court_id and b.day == day and b.start_hour == hour
            for b in self._active()
        )

    @staticmethod
    def parse_date(value: str) -> date:
        try:
            return date.fromisoformat(value)
        except (TypeError, ValueError):
            raise BookingError(f"Invalid date '{value}'. Use YYYY-MM-DD.") from None

    def _court_slot_problem(self, court: Court, day: date, hour: int) -> str | None:
        """Return why a court slot can't be booked by anyone, or None if it's open.

        Covers rules 1-5, 12 and 13 (everything not specific to the user).
        """
        loc = self.locations[court.location_id]
        hours = loc.hours_on(day)

        # Rule 5: closed dates / closed weekdays
        if hours is None:
            return f"{loc.name} is closed on {day.isoformat()} ({day:%A})."

        # Rule 1: whole-hour slots within operating hours
        if not (hours.open_hour <= hour <= hours.close_hour - 1):
            return (
                f"{loc.name} is open {hours.open_hour:02d}:00-{hours.close_hour:02d}:00 on "
                f"{day:%A}s; slots can start from {hours.open_hour:02d}:00 and the last "
                f"slot starts at {hours.close_hour - 1:02d}:00."
            )

        # Rule 3: not in the past (location's local time)
        now = self.local_now(loc)
        if self._slot_start(loc, day, hour) <= now:
            return f"That slot has already started or is in the past (local time is {now:%Y-%m-%d %H:%M})."

        # Rule 4: booking window
        last_day = now.date() + timedelta(days=MAX_ADVANCE_DAYS)
        if day > last_day:
            return (
                f"Bookings open {MAX_ADVANCE_DAYS} days in advance; the latest bookable date "
                f"is {last_day.isoformat()}."
            )

        # Rule 12: unlit outdoor courts
        if not court.indoor and not court.has_lights and hour + 1 > UNLIT_COURT_LAST_END_HOUR:
            return (
                f"{court.name} is an outdoor court without floodlights; the last slot starts at "
                f"{UNLIT_COURT_LAST_END_HOUR - 1:02d}:00."
            )

        # Rule 13: maintenance blackouts
        for m in court.maintenance:
            if m.day == day and m.start_hour <= hour < m.end_hour:
                return (
                    f"{court.name} is closed for maintenance {m.start_hour:02d}:00-"
                    f"{m.end_hour:02d}:00 on {day.isoformat()} ({m.reason})."
                )

        # Rule 2: no double booking
        if self._court_booked(court.id, day, hour):
            return f"{court.name} is already booked {hour:02d}:00-{hour + 1:02d}:00 on {day.isoformat()}."

        return None

    # ---- queries ---------------------------------------------------------

    def list_locations(self) -> list[dict]:
        out = []
        for loc in self.locations.values():
            days = {}
            for wd, name in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
                h = loc.hours.get(wd)
                days[name] = f"{h.open_hour:02d}:00-{h.close_hour:02d}:00" if h else "closed"
            out.append(
                {
                    "id": loc.id,
                    "name": loc.name,
                    "address": loc.address,
                    "timezone": loc.timezone,
                    "opening_hours": days,
                    "closed_dates": sorted(d.isoformat() for d in loc.closed_dates),
                    "price_per_hour": {
                        "currency": CURRENCY,
                        "off_peak": loc.off_peak_price,
                        "peak": loc.peak_price,
                        "peak_times": "Mon-Fri, slots starting 17:00-20:00",
                    },
                    "court_count": sum(1 for c in self.courts.values() if c.location_id == loc.id),
                }
            )
        return out

    def list_courts(
        self, location_id: str, surface: str | None = None, indoor: bool | None = None
    ) -> list[dict]:
        self._location(location_id)
        courts = [c for c in self.courts.values() if c.location_id == location_id]
        if surface:
            courts = [c for c in courts if c.surface == surface.lower()]
        if indoor is not None:
            courts = [c for c in courts if c.indoor == indoor]
        return [
            {
                "id": c.id,
                "name": c.name,
                "surface": c.surface,
                "indoor": c.indoor,
                "has_lights": c.has_lights,
            }
            for c in courts
        ]

    def check_availability(
        self, location_id: str, day_str: str, court_id: str | None = None
    ) -> dict:
        loc = self._location(location_id)
        day = self.parse_date(day_str)
        hours = loc.hours_on(day)
        if hours is None:
            return {"location": loc.name, "date": day.isoformat(), "open": False, "courts": []}

        courts = [c for c in self.courts.values() if c.location_id == location_id]
        if court_id:
            court = self._court(court_id)
            if court.location_id != location_id:
                raise BookingError(f"Court '{court_id}' is not at {loc.name}.")
            courts = [court]

        result = []
        for court in courts:
            free = [
                {
                    "start_hour": h,
                    "slot": f"{h:02d}:00-{h + 1:02d}:00",
                    "price": self.price_for(loc, day, h),
                }
                for h in range(hours.open_hour, hours.close_hour)
                if self._court_slot_problem(court, day, h) is None
            ]
            result.append({"court_id": court.id, "court": court.name, "available_slots": free})

        return {
            "location": loc.name,
            "date": day.isoformat(),
            "open": True,
            "opening_hours": f"{hours.open_hour:02d}:00-{hours.close_hour:02d}:00",
            "currency": CURRENCY,
            "courts": result,
        }

    def list_user_bookings(self, user_id: str) -> list[dict]:
        user_id = user_id.strip().lower()
        out = []
        for b in sorted(self._active(), key=lambda b: (b.day, b.start_hour)):
            if b.user_id != user_id:
                continue
            loc = self.locations[b.location_id]
            if self._slot_start(loc, b.day, b.start_hour) + timedelta(hours=1) <= self.local_now(loc):
                continue  # already finished
            d = b.to_dict()
            d["court"] = self.courts[b.court_id].name
            d["location"] = loc.name
            out.append(d)
        return out

    # ---- commands --------------------------------------------------------

    def book(self, court_id: str, day_str: str, start_hour: int, user_id: str) -> dict:
        user_id = (user_id or "").strip().lower()
        if not user_id:
            raise BookingError("A user id is required to make a booking.")
        court = self._court(court_id)
        loc = self.locations[court.location_id]
        day = self.parse_date(day_str)
        if not isinstance(start_hour, int) or not 0 <= start_hour <= 23:
            raise BookingError("start_hour must be a whole hour between 0 and 23.")

        with self._lock:
            problem = self._court_slot_problem(court, day, start_hour)
            if problem:
                raise BookingError(problem)

            now = self.local_now(loc)
            mine = [b for b in self._active() if b.user_id == user_id]
            upcoming = [
                b
                for b in mine
                if self._slot_start(self.locations[b.location_id], b.day, b.start_hour) > now
            ]

            # Rule 7: limit on upcoming bookings
            if len(upcoming) >= MAX_ACTIVE_BOOKINGS_PER_USER:
                raise BookingError(
                    f"You already have {len(upcoming)} upcoming bookings; the limit is "
                    f"{MAX_ACTIVE_BOOKINGS_PER_USER}. Cancel one to book another."
                )

            same_day = [b for b in mine if b.day == day]

            # Rule 8: one court per hour per user
            clash = next((b for b in same_day if b.start_hour == start_hour), None)
            if clash:
                raise BookingError(
                    f"You already have {self.courts[clash.court_id].name} booked at "
                    f"{start_hour:02d}:00 on {day.isoformat()}."
                )

            # Rule 6: daily hour limit
            if len(same_day) >= MAX_HOURS_PER_USER_PER_DAY:
                raise BookingError(
                    f"You can book at most {MAX_HOURS_PER_USER_PER_DAY} hours per day and already "
                    f"have {len(same_day)} on {day.isoformat()}."
                )

            # Rule 9: max consecutive slots on the same court
            hours_on_court = {b.start_hour for b in same_day if b.court_id == court.id}
            run = 1
            h = start_hour - 1
            while h in hours_on_court:
                run, h = run + 1, h - 1
            h = start_hour + 1
            while h in hours_on_court:
                run, h = run + 1, h + 1
            if run > MAX_CONSECUTIVE_SLOTS:
                raise BookingError(
                    f"You can book at most {MAX_CONSECUTIVE_SLOTS} back-to-back slots on the same court."
                )

            booking = Booking(
                id=f"BK{next(self._ids):04d}",
                court_id=court.id,
                location_id=loc.id,
                user_id=user_id,
                day=day,
                start_hour=start_hour,
                price=self.price_for(loc, day, start_hour),
                created_at=now,
            )
            self.bookings[booking.id] = booking

        d = booking.to_dict()
        d["court"] = court.name
        d["location"] = loc.name
        return d

    def cancel(self, booking_id: str, user_id: str) -> dict:
        user_id = (user_id or "").strip().lower()
        with self._lock:
            b = self.bookings.get(booking_id)
            if b is None or b.status != "confirmed":
                raise BookingError(f"No active booking with id '{booking_id}'.")

            # Rule 10: only the owner can cancel
            if b.user_id != user_id:
                raise BookingError("Only the person who made a booking can cancel it.")

            # Rule 11: cancellation cutoff
            loc = self.locations[b.location_id]
            start = self._slot_start(loc, b.day, b.start_hour)
            if start - self.local_now(loc) < timedelta(hours=CANCELLATION_CUTOFF_HOURS):
                raise BookingError(
                    f"Bookings can't be cancelled less than {CANCELLATION_CUTOFF_HOURS} hours "
                    f"before they start."
                )

            b.status = "cancelled"
        d = b.to_dict()
        d["court"] = self.courts[b.court_id].name
        d["location"] = loc.name
        return d


# ---------------------------------------------------------------------------
# Dummy data
# ---------------------------------------------------------------------------

_HOLIDAYS = frozenset({date(2026, 12, 25), date(2026, 12, 26), date(2027, 1, 1)})


def _weekly(weekday: OpeningHours, weekend: OpeningHours) -> dict[int, OpeningHours]:
    return {**{d: weekday for d in range(5)}, 5: weekend, 6: weekend}


def build_dummy_service(now: Callable[[], datetime] | None = None) -> BookingService:
    locations = [
        Location(
            id="riverside",
            name="Riverside Tennis Club",
            address="12 Embankment Road",
            timezone="Europe/London",
            hours=_weekly(OpeningHours(7, 22), OpeningHours(8, 20)),
            closed_dates=_HOLIDAYS,
            off_peak_price=12.0,
            peak_price=18.0,
        ),
        Location(
            id="parkview",
            name="Parkview Courts",
            address="3 Park Lane",
            timezone="Europe/London",
            hours=_weekly(OpeningHours(8, 21), OpeningHours(9, 18)),
            closed_dates=_HOLIDAYS,
            off_peak_price=8.0,
            peak_price=12.0,
        ),
        Location(
            id="city-indoor",
            name="City Indoor Tennis Centre",
            address="40 Market Street",
            timezone="Europe/London",
            # closed on Sundays
            hours={**{d: OpeningHours(6, 23) for d in range(5)}, 5: OpeningHours(8, 22)},
            closed_dates=_HOLIDAYS,
            off_peak_price=20.0,
            peak_price=28.0,
        ),
    ]

    # A maintenance window two days from service start, so it shows up in demos.
    demo_day = (now() if now else datetime.now(ZoneInfo("Europe/London"))).date() + timedelta(days=2)
    resurfacing = (Maintenance(demo_day, 8, 12, "line repainting"),)

    courts = [
        Court("riverside-1", "riverside", "Riverside Court 1", "hard", False, True),
        Court("riverside-2", "riverside", "Riverside Court 2", "hard", False, True, resurfacing),
        Court("riverside-3", "riverside", "Riverside Court 3", "clay", False, False),
        Court("riverside-4", "riverside", "Riverside Court 4", "grass", False, False),
        Court("parkview-1", "parkview", "Parkview Court 1", "hard", False, False),
        Court("parkview-2", "parkview", "Parkview Court 2", "hard", False, False),
        Court("city-indoor-1", "city-indoor", "City Indoor Court 1", "hard", True, True),
        Court("city-indoor-2", "city-indoor", "City Indoor Court 2", "hard", True, True),
        Court("city-indoor-3", "city-indoor", "City Indoor Court 3", "clay", True, True),
    ]
    return BookingService(locations, courts, now=now)
