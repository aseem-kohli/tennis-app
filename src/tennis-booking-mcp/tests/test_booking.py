from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from booking import BookingError, build_dummy_service

LONDON = ZoneInfo("Europe/London")


class Clock:
    def __init__(self, dt: datetime):
        self.dt = dt

    def __call__(self) -> datetime:
        return self.dt


@pytest.fixture
def clock():
    # Monday 2026-11-09 09:30 London time
    return Clock(datetime(2026, 11, 9, 9, 30, tzinfo=LONDON))


@pytest.fixture
def svc(clock):
    return build_dummy_service(now=clock)


TUE = "2026-11-10"  # weekday
SAT = "2026-11-14"


def test_happy_path_booking(svc):
    b = svc.book("riverside-1", TUE, 10, "Alice")
    assert b["id"] == "BK0001"
    assert b["slot"] == "10:00-11:00"
    assert b["user_id"] == "alice"
    assert b["price"] == 12.0


def test_rule1_outside_operating_hours(svc):
    with pytest.raises(BookingError, match="last slot starts at 21:00"):
        svc.book("riverside-1", TUE, 22, "alice")
    with pytest.raises(BookingError, match="open 07:00"):
        svc.book("riverside-1", TUE, 6, "alice")
    # weekend hours differ (08-20)
    with pytest.raises(BookingError):
        svc.book("riverside-1", SAT, 20, "alice")
    assert svc.book("riverside-1", TUE, 21, "alice")


def test_rule2_no_double_booking(svc):
    svc.book("riverside-1", TUE, 10, "alice")
    with pytest.raises(BookingError, match="already booked"):
        svc.book("riverside-1", TUE, 10, "bob")


def test_rule3_no_past_slots(svc):
    with pytest.raises(BookingError, match="past"):
        svc.book("riverside-1", "2026-11-09", 9, "alice")  # started at 09:00, now 09:30
    assert svc.book("riverside-1", "2026-11-09", 10, "alice")


def test_rule4_booking_window(svc):
    assert svc.book("riverside-1", "2026-11-23", 10, "alice")  # +14 days
    with pytest.raises(BookingError, match="14 days"):
        svc.book("riverside-1", "2026-11-24", 10, "alice")


def test_rule5_closed_dates_and_days(svc, clock):
    with pytest.raises(BookingError, match="closed"):
        svc.book("city-indoor-1", "2026-11-15", 10, "alice")  # Sunday
    clock.dt = datetime(2026, 12, 20, 9, tzinfo=LONDON)
    with pytest.raises(BookingError, match="closed"):
        svc.book("riverside-1", "2026-12-25", 10, "alice")


def test_rule6_daily_hour_limit(svc):
    svc.book("riverside-1", TUE, 10, "alice")
    svc.book("parkview-1", TUE, 14, "alice")
    with pytest.raises(BookingError, match="at most 2 hours per day"):
        svc.book("city-indoor-1", TUE, 18, "alice")


def test_rule7_active_booking_limit(svc):
    for i, day in enumerate(["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13"]):
        svc.book("riverside-1", day, 10, "alice")
    with pytest.raises(BookingError, match="limit is 4"):
        svc.book("riverside-1", "2026-11-16", 10, "alice")


def test_rule8_one_court_per_hour(svc):
    svc.book("riverside-1", TUE, 10, "alice")
    with pytest.raises(BookingError, match="already have"):
        svc.book("riverside-2", TUE, 10, "alice")


def test_rule9_consecutive_limit(svc, monkeypatch):
    import booking

    # Rule 6 normally caps a day at 2 hours, so raise it to exercise rule 9 alone.
    monkeypatch.setattr(booking, "MAX_HOURS_PER_USER_PER_DAY", 5)
    svc.book("riverside-1", TUE, 10, "alice")
    svc.book("riverside-1", TUE, 11, "alice")
    with pytest.raises(BookingError, match="back-to-back"):
        svc.book("riverside-1", TUE, 12, "alice")
    with pytest.raises(BookingError, match="back-to-back"):
        svc.book("riverside-1", TUE, 9, "alice")


def test_rule10_only_owner_cancels(svc):
    b = svc.book("riverside-1", TUE, 10, "alice")
    with pytest.raises(BookingError, match="Only the person"):
        svc.cancel(b["id"], "bob")
    assert svc.cancel(b["id"], "ALICE")["status"] == "cancelled"
    # slot is free again
    assert svc.book("riverside-1", TUE, 10, "bob")


def test_rule11_cancellation_cutoff(svc, clock):
    b = svc.book("riverside-1", "2026-11-09", 11, "alice")  # starts in 1.5h
    with pytest.raises(BookingError, match="2 hours"):
        svc.cancel(b["id"], "alice")


def test_rule12_unlit_outdoor_courts(svc):
    with pytest.raises(BookingError, match="floodlights"):
        svc.book("riverside-3", TUE, 19, "alice")
    assert svc.book("riverside-3", TUE, 18, "alice")
    assert svc.book("riverside-1", TUE, 19, "bob")  # lit court is fine


def test_rule13_maintenance(svc):
    # dummy data puts riverside-2 under maintenance 08-12, two days after "now"
    with pytest.raises(BookingError, match="maintenance"):
        svc.book("riverside-2", "2026-11-11", 9, "alice")
    assert svc.book("riverside-2", "2026-11-11", 12, "alice")


def test_rule14_peak_pricing(svc):
    assert svc.book("riverside-1", TUE, 18, "alice")["price"] == 18.0
    assert svc.book("riverside-1", SAT, 18, "bob")["price"] == 12.0


def test_availability_excludes_unbookable_slots(svc):
    svc.book("riverside-1", TUE, 10, "alice")
    avail = svc.check_availability("riverside", TUE)
    by_court = {c["court_id"]: [s["start_hour"] for s in c["available_slots"]] for c in avail["courts"]}
    assert 10 not in by_court["riverside-1"]
    assert by_court["riverside-1"][0] == 7 and by_court["riverside-1"][-1] == 21
    assert max(by_court["riverside-3"]) == 18  # unlit
    assert svc.check_availability("city-indoor", "2026-11-15")["open"] is False


def test_list_my_bookings(svc):
    svc.book("riverside-1", TUE, 10, "alice")
    svc.book("parkview-1", "2026-11-11", 10, "alice")
    svc.book("parkview-2", "2026-11-11", 10, "bob")
    mine = svc.list_user_bookings("Alice")
    assert [b["court_id"] for b in mine] == ["riverside-1", "parkview-1"]


def test_unknown_ids_and_bad_input(svc):
    with pytest.raises(BookingError, match="Unknown court"):
        svc.book("nope", TUE, 10, "alice")
    with pytest.raises(BookingError, match="YYYY-MM-DD"):
        svc.book("riverside-1", "10/11/2026", 10, "alice")
    with pytest.raises(BookingError, match="user id"):
        svc.book("riverside-1", TUE, 10, "  ")
    with pytest.raises(BookingError, match="Unknown location"):
        svc.list_courts("nowhere")
