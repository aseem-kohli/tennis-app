# Tennis Booking MCP Server

An MCP server (streamable HTTP) for booking tennis courts. It uses in-memory dummy data, so bookings reset whenever the server restarts.

- `booking.py`: data models, dummy data and all booking rules (no MCP code)
- `server.py`: MCP tool definitions
- `tests/`: unit tests for the rules

## Run locally

```bash
uv sync
uv run python server.py      # http://localhost:8000/mcp
uv run pytest                # run the rule tests
```

Set `MCP_HOST` and `MCP_PORT` to change the bind address (use `MCP_HOST=0.0.0.0` in a container).

## Run in Docker

```bash
docker build -t tennis-booking-mcp .
docker run --rm -p 8000:8000 tennis-booking-mcp   # http://localhost:8000/mcp
```

The agent's default `TENNIS_MCP_URL` (`http://localhost:8000/mcp`) works with either way of running the server.

## Deploy to Azure

The server runs as the Container App `tennis-booking-mcp` in `rg-akohli123-tennisapp`, with exactly one replica because bookings are held in memory. After the first-time setup in the [root README](../../README.md#deploy-this-demo), redeploy from this folder with:

```bash
azd deploy      # builds the image in the app's registry and rolls out a new revision
```

## Tools

`get_current_time`, `list_locations`, `list_courts`, `check_availability`, `book_court`, `cancel_booking`, `list_my_bookings`

## Booking rules

1. Slots are 1 hour, start on the hour, and must fit inside the location's opening hours (which differ by weekday)
2. A court can't be double-booked
3. No bookings in the past (location's local time)
4. Bookings open at most 14 days ahead
5. Locations are closed on their closed days and holidays
6. A user can book at most 2 hours per day
7. A user can hold at most 4 upcoming bookings
8. A user can't book two courts in the same hour
9. A user can book at most 2 back-to-back slots on the same court
10. Only the person who made a booking can cancel it
11. Bookings can't be cancelled less than 2 hours before they start
12. Outdoor courts without floodlights must finish by 19:00
13. Courts can be closed for maintenance windows
14. Peak pricing applies Mon–Fri to slots starting 17:00–20:00

Limits are constants at the top of `booking.py`.

`user_id` is not authenticated: callers can pass any value.
