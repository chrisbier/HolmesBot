"""Weather plugin using the National Weather Service API.

Usage:
    - DM: "weather" or "weather <city/state>"
    - MUC: "@HolmesBot weather" or "@HolmesBot weather <city/state>"
    - Default location: Gladstone, MO
"""

import logging
from typing import Any

import requests

from . import Plugin

log = logging.getLogger(__name__)

# Default location
DEFAULT_LOCATION = "Gladstone, MO"

# NWS API base URL
NWS_API = "https://api.weather.gov"

# OpenStreetMap Nominatim for geocoding
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# HTTP headers for APIs
_HEADERS = {
    "User-Agent": "HolmesBot/0.1.0",
}


class WeatherPlugin(Plugin):
    """Weather forecast plugin using NWS API."""

    description = "5-day NWS weather forecast"
    public = True

    def __init__(self, default_location: str = DEFAULT_LOCATION) -> None:
        self.default_location = default_location

    def get_command_prefixes(self) -> list[str]:
        return ["weather", "w"]

    async def handle_command(self, bot: Any, msg: dict[str, Any], args: str) -> str | None:
        location = args.strip() if args.strip() else self.default_location
        # Guard against absurd queries (e.g. accidentally re-geocoding a
        # previous error message) before hitting the geocoder
        if len(location) > 100:
            return "Location query is too long. Try a city name like 'Springfield, MO'."
        try:
            return await self.get_forecast(location)
        except requests.exceptions.Timeout:
            return "The weather service timed out. Try again later."
        except requests.exceptions.ConnectionError:
            return "Could not reach the weather service. Is the network available?"
        except Exception as exc:  # pylint: disable=broad-exception-caught
            log.exception("Weather plugin error")
            return f"Weather lookup failed: {exc}"

    async def get_forecast(self, location: str) -> str:
        """Fetch and format the 7-day forecast from NWS API."""
        # Step 1: Geocode the location
        lat, lon = await self._geocode(location)
        log.info("Geocoded %s -> lat=%s, lon=%s", location, lat, lon)

        # Step 2: Get grid point from NWS
        grid = await self._get_grid(lat, lon)

        # Step 3: Fetch forecast
        forecast_url = grid["properties"]["forecast"]
        resp = requests.get(forecast_url, timeout=10)
        resp.raise_for_status()
        data = resp.json()

        # Step 4: Format the response
        return self._format_forecast(data, location)

    async def _geocode(self, location: str) -> tuple[float, float]:
        """Convert location name to (lat, lon) using Nominatim."""
        params: dict[str, str | int] = {
            "q": location,
            "format": "json",
            "limit": 1,
        }
        resp = requests.get(NOMINATIM_URL, params=params, headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        results = resp.json()

        if not results:
            raise ValueError(f"Location not found: {location}")

        lat = float(results[0]["lat"])
        lon = float(results[0]["lon"])
        return lat, lon

    async def _get_grid(self, lat: float, lon: float) -> dict[str, Any]:
        """Get NWS grid point from coordinates."""
        url = f"{NWS_API}/points/{lat},{lon}"
        resp = requests.get(url, timeout=10)
        if resp.status_code == 404:
            raise ValueError(
                f"Location outside NWS coverage area (lat={lat}, lon={lon}). "
                "Try a location within the United States."
            )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        return data

    @staticmethod
    def _format_forecast(data: dict[str, Any], location: str) -> str:
        """Format forecast data into a readable string."""
        periods = data.get("properties", {}).get("periods", [])[:5]
        if not periods:
            return f"No forecast available for {location}."

        lines = [f"Weather for {location}:"]
        for p in periods:
            name = p.get("name", "")
            temp = p.get("temperature", "?")
            unit = p.get("temperatureUnit", "F")
            wind = p.get("windSpeed", "")
            wind_dir = p.get("windDirection", "")
            short_forecast = p.get("shortForecast", "")

            time_label = name if name else "Today"
            lines.append(
                f"  {time_label}: {short_forecast}\n  {temp}\u00b0{unit}, {wind} {wind_dir}"
            )

        return "\n".join(lines)
