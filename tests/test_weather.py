"""Tests for the Weather plugin."""

from unittest.mock import MagicMock, patch

import pytest
import requests

from holmesbot.plugins.weather import WeatherPlugin


def _make_msg(body: str, sender: str = "user@example.com"):
    msg = {"type": "chat", "body": body, "from": MagicMock(bare=sender)}
    return msg


# --- Mock response data ---

GEOCODE_RESPONSE = [{"lat": "39.0", "lon": "-94.5", "display_name": "Gladstone, MO"}]

GRID_RESPONSE = {
    "properties": {
        "forecast": "https://api.weather.gov/forecasts/point/39.0,-94.5",
    }
}

FORECAST_RESPONSE = {
    "properties": {
        "periods": [
            {
                "name": "Today",
                "temperature": 72,
                "temperatureUnit": "F",
                "windSpeed": "5 mph",
                "windDirection": "NW",
                "shortForecast": "Sunny",
            },
            {
                "name": "Tonight",
                "temperature": 55,
                "temperatureUnit": "F",
                "windSpeed": "3 mph",
                "windDirection": "N",
                "shortForecast": "Clear",
            },
            {
                "name": "Saturday",
                "temperature": 70,
                "temperatureUnit": "F",
                "windSpeed": "8 mph",
                "windDirection": "SW",
                "shortForecast": "Partly Cloudy",
            },
            {
                "name": "Saturday Night",
                "temperature": 52,
                "temperatureUnit": "F",
                "windSpeed": "4 mph",
                "windDirection": "N",
                "shortForecast": "Mostly Clear",
            },
            {
                "name": "Sunday",
                "temperature": 68,
                "temperatureUnit": "F",
                "windSpeed": "6 mph",
                "windDirection": "NE",
                "shortForecast": "Sunny",
            },
            # 6th and 7th should be truncated
            {
                "name": "Sunday Night",
                "temperature": 50,
                "temperatureUnit": "F",
                "windSpeed": "2 mph",
                "windDirection": "E",
                "shortForecast": "Clear",
            },
            {
                "name": "Monday",
                "temperature": 65,
                "temperatureUnit": "F",
                "windSpeed": "7 mph",
                "windDirection": "SE",
                "shortForecast": "Showers",
            },
        ]
    }
}


class TestWeatherPlugin:
    """Test the Weather plugin."""

    def test_command_prefixes(self):
        plugin = WeatherPlugin()
        assert plugin.get_command_prefixes() == ["weather", "w"]

    def test_default_location(self):
        plugin = WeatherPlugin()
        assert plugin.default_location == "Gladstone, MO"

    def test_custom_default_location(self):
        plugin = WeatherPlugin(default_location="Tulsa, OK")
        assert plugin.default_location == "Tulsa, OK"

    @pytest.mark.asyncio
    async def test_no_args_uses_default(self):
        plugin = WeatherPlugin(default_location="Test City, ST")
        msg = _make_msg("weather")

        with patch("requests.get") as mock_get:
            # First call: geocode, Second: grid, Third: forecast
            geo_resp = MagicMock()
            geo_resp.json.return_value = GEOCODE_RESPONSE
            geo_resp.raise_for_status = MagicMock()

            grid_resp = MagicMock()
            grid_resp.json.return_value = GRID_RESPONSE
            grid_resp.raise_for_status = MagicMock()
            grid_resp.status_code = 200

            forecast_resp = MagicMock()
            forecast_resp.json.return_value = FORECAST_RESPONSE
            forecast_resp.raise_for_status = MagicMock()

            mock_get.side_effect = [geo_resp, grid_resp, forecast_resp]
            result = await plugin.handle_command(None, msg, "")

        assert "Test City, ST" in result
        assert "Sunny" in result

    @pytest.mark.asyncio
    async def test_explicit_location(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather Kansas City, MO")

        with patch("requests.get") as mock_get:
            geo_resp = MagicMock()
            geo_resp.json.return_value = [{"lat": "39.1", "lon": "-94.6"}]
            geo_resp.raise_for_status = MagicMock()

            grid_resp = MagicMock()
            grid_resp.json.return_value = GRID_RESPONSE
            grid_resp.raise_for_status = MagicMock()
            grid_resp.status_code = 200

            forecast_resp = MagicMock()
            forecast_resp.json.return_value = FORECAST_RESPONSE
            forecast_resp.raise_for_status = MagicMock()

            mock_get.side_effect = [geo_resp, grid_resp, forecast_resp]
            result = await plugin.handle_command(None, msg, "Kansas City, MO")

        assert "Kansas City, MO" in result
        # Verify geocode was called with the right location
        assert mock_get.call_args_list[0][1]["params"]["q"] == "Kansas City, MO"

    @pytest.mark.asyncio
    async def test_location_too_long(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather " + "x" * 150)

        result = await plugin.handle_command(None, msg, "x" * 150)
        assert "too long" in result

    @pytest.mark.asyncio
    async def test_geocode_not_found(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather Nowhereland")

        with patch("requests.get") as mock_get:
            geo_resp = MagicMock()
            geo_resp.json.return_value = []  # No results
            geo_resp.raise_for_status = MagicMock()
            mock_get.return_value = geo_resp

            result = await plugin.handle_command(None, msg, "Nowhereland")

        assert "lookup failed" in result or "not found" in result.lower()

    @pytest.mark.asyncio
    async def test_grid_not_found(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather London, UK")

        with patch("requests.get") as mock_get:
            geo_resp = MagicMock()
            geo_resp.json.return_value = [{"lat": "51.5", "lon": "-0.1"}]
            geo_resp.raise_for_status = MagicMock()

            grid_resp = MagicMock()
            grid_resp.status_code = 404
            grid_resp.raise_for_status = MagicMock()

            mock_get.side_effect = [geo_resp, grid_resp]
            result = await plugin.handle_command(None, msg, "London, UK")

        assert "outside NWS coverage" in result or "lookup failed" in result

    @pytest.mark.asyncio
    async def test_timeout(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather")

        with patch("requests.get", side_effect=requests.Timeout("timed out")):
            result = await plugin.handle_command(None, msg, "")

        assert "timed out" in result

    @pytest.mark.asyncio
    async def test_connection_error(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather")

        with patch("requests.get", side_effect=requests.ConnectionError("refused")):
            result = await plugin.handle_command(None, msg, "")

        assert "Could not reach" in result

    @pytest.mark.asyncio
    async def test_generic_error(self):
        plugin = WeatherPlugin()
        msg = _make_msg("weather")

        with patch("requests.get", side_effect=Exception("boom")):
            result = await plugin.handle_command(None, msg, "")

        assert "Weather lookup failed" in result

    @pytest.mark.asyncio
    async def test_format_forecast_truncates_to_5(self):
        """Only first 5 periods should be shown."""
        result = WeatherPlugin._format_forecast(FORECAST_RESPONSE, "Test")
        assert "Today" in result
        assert "Sunday" in result
        assert "Sunday Night" not in result  # 6th period truncated
        assert "Monday" not in result  # 7th period truncated

    @pytest.mark.asyncio
    async def test_format_forecast_no_periods(self):
        data = {"properties": {"periods": []}}
        result = WeatherPlugin._format_forecast(data, "Nowhere")
        assert "No forecast available" in result

    @pytest.mark.asyncio
    async def test_format_forecast_includes_temperature(self):
        result = WeatherPlugin._format_forecast(FORECAST_RESPONSE, "Test")
        assert "72°F" in result
        assert "55°F" in result

    @pytest.mark.asyncio
    async def test_format_forecast_includes_wind(self):
        result = WeatherPlugin._format_forecast(FORECAST_RESPONSE, "Test")
        assert "5 mph NW" in result

    @pytest.mark.asyncio
    async def test_format_forecast_includes_short_forecast(self):
        result = WeatherPlugin._format_forecast(FORECAST_RESPONSE, "Test")
        assert "Sunny" in result
        assert "Clear" in result
        assert "Partly Cloudy" in result

    @pytest.mark.asyncio
    async def test_format_forecast_header(self):
        result = WeatherPlugin._format_forecast(FORECAST_RESPONSE, "Springfield, MO")
        assert result.startswith("Weather for Springfield, MO:")

    @pytest.mark.asyncio
    async def test_w_prefix(self):
        """The 'w' prefix should also work."""
        plugin = WeatherPlugin()
        msg = _make_msg("w")

        with patch("requests.get") as mock_get:
            geo_resp = MagicMock()
            geo_resp.json.return_value = GEOCODE_RESPONSE
            geo_resp.raise_for_status = MagicMock()

            grid_resp = MagicMock()
            grid_resp.json.return_value = GRID_RESPONSE
            grid_resp.raise_for_status = MagicMock()
            grid_resp.status_code = 200

            forecast_resp = MagicMock()
            forecast_resp.json.return_value = FORECAST_RESPONSE
            forecast_resp.raise_for_status = MagicMock()

            mock_get.side_effect = [geo_resp, grid_resp, forecast_resp]
            result = await plugin.handle_command(None, msg, "")

        assert "Gladstone, MO" in result
