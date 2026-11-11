"""Tennis court booking MCP server (streamable HTTP).

Run locally:  uv run python server.py   ->  http://localhost:8000/mcp
"""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from booking import BookingService, build_dummy_service

service: BookingService = build_dummy_service()

mcp = FastMCP(
    "tennis-booking",
    instructions=(
        "Book tennis courts at a set of tennis locations. Slots are 1 hour and start on "
        "the hour. Use get_current_time to resolve relative dates such as 'tomorrow'. "
        "Use check_availability before book_court."
    ),
    host=os.getenv("MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("MCP_PORT", "8000")),
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
def get_current_time(location_id: str | None = None) -> dict:
    """Get the current date, time and weekday, in a location's local timezone if given.

    Use this to turn relative dates ('today', 'tomorrow', 'Saturday') into YYYY-MM-DD.
    """
    loc = service.locations.get(location_id) if location_id else next(iter(service.locations.values()))
    if loc is None:
        loc = next(iter(service.locations.values()))
    now = service.local_now(loc)
    return {
        "date": now.date().isoformat(),
        "time": now.strftime("%H:%M"),
        "weekday": now.strftime("%A"),
        "timezone": loc.timezone,
    }


@mcp.tool()
def list_locations() -> list[dict]:
    """List all tennis locations with their opening hours, closed dates and prices."""
    return service.list_locations()


@mcp.tool()
def list_courts(location_id: str, surface: str | None = None, indoor: bool | None = None) -> list[dict]:
    """List the courts at a location.

    Args:
        location_id: Location id from list_locations (e.g. 'riverside').
        surface: Optional filter: 'hard', 'clay' or 'grass'.
        indoor: Optional filter: true for indoor courts, false for outdoor.
    """
    return service.list_courts(location_id, surface, indoor)


@mcp.tool()
def check_availability(location_id: str, date: str, court_id: str | None = None) -> dict:
    """List the free 1-hour slots (with prices) for each court at a location on a date.

    Args:
        location_id: Location id from list_locations.
        date: Date in YYYY-MM-DD format.
        court_id: Optional court id to check a single court.
    """
    return service.check_availability(location_id, date, court_id)


@mcp.tool()
def book_court(court_id: str, date: str, start_hour: int, user_id: str) -> dict:
    """Book a court for one 1-hour slot. Call once per hour to book multiple slots.

    Args:
        court_id: Court id from list_courts or check_availability (e.g. 'riverside-1').
        date: Date in YYYY-MM-DD format.
        start_hour: Slot start hour in 24h local time, e.g. 18 for 18:00-19:00.
        user_id: The id or name of the person booking.
    """
    return service.book(court_id, date, start_hour, user_id)


@mcp.tool()
def cancel_booking(booking_id: str, user_id: str) -> dict:
    """Cancel a booking. Only the person who made it can cancel, up to 2 hours before it starts.

    Args:
        booking_id: Booking id, e.g. 'BK0001'.
        user_id: The id or name of the person who made the booking.
    """
    return service.cancel(booking_id, user_id)


@mcp.tool()
def list_my_bookings(user_id: str) -> list[dict]:
    """List a user's upcoming confirmed bookings.

    Args:
        user_id: The id or name of the person.
    """
    return service.list_user_bookings(user_id)


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
