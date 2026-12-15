"""Home Assistant plugin for querying states and calling services."""

import asyncio
import logging
import os

import requests

from holmesbot.plugins import Plugin

log = logging.getLogger(__name__)


class HomeAssistantPlugin(Plugin):
    """Query and control Home Assistant entities.

    Commands:
        ha <entity_id>                          — get entity state
        ha call <domain>.<service> <entity_id>  — call a service on an entity

    Examples:
        ha light.kitchen
        ha call light.turn_on light.kitchen
        ha call light.turn_off light.kitchen
        ha call climate.set_temperature climate.living_room

    DM-only: this plugin cannot be used from MUC (group chat).

    Configuration (environment variables):
        HA_URL: Home Assistant base URL (default: http://homeassistant.local:8123)
        HA_TOKEN: Long-lived access token (required for this plugin to work)
    """

    description = "Home Assistant entity state + service calls (DM only)"
    dm_only = True

    def __init__(
        self,
        url: str | None = None,
        token: str | None = None,
    ) -> None:
        self._url = (url or os.environ.get("HA_URL", "http://homeassistant.local:8123")).rstrip("/")
        self._token = token or os.environ.get("HA_TOKEN", "")
        if not self._token:
            log.warning("HA_TOKEN not set — Home Assistant plugin will not work")

    def get_command_prefixes(self) -> list[str]:
        return ["ha"]

    async def handle_command(self, bot: object, msg: dict[str, object], args: str) -> str | None:
        """Handle Home Assistant commands."""
        if not args:
            return "Usage:\n  ha <entity_id>\n  ha call <domain>.<service> <entity_id>"

        parts = args.split(None, 2)
        if not parts:
            return None

        if parts[0] == "call":
            if len(parts) < 3:
                return "Usage: ha call <domain>.<service> <entity_id>"
            service_spec = parts[1]
            entity_id = parts[2].strip()
            if "." not in service_spec:
                return "Service must be in form domain.service (e.g. light.turn_on)"
            domain, service = service_spec.split(".", 1)
            return await self._call_service(domain, service, entity_id)
        else:
            entity_id = parts[0]
            return await self._get_state(entity_id)

    async def _get_state(self, entity_id: str) -> str:
        """Fetch and format an entity's state."""
        if not self._token:
            return "Home Assistant not configured (HA_TOKEN missing)."

        def _fetch() -> dict[str, object]:
            resp = requests.get(
                f"{self._url}/api/states/{entity_id}",
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=10,
            )
            resp.raise_for_status()
            return resp.json()  # type: ignore[no-any-return]

        try:
            data = await asyncio.to_thread(_fetch)
        except requests.ConnectionError:
            return f"Could not reach Home Assistant at {self._url}."
        except requests.Timeout:
            return "Home Assistant request timed out."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            if status == 404:
                return f"Entity '{entity_id}' not found."
            if status == 401:
                return "Home Assistant authentication failed."
            return f"Home Assistant error: {status}"
        except Exception:
            log.exception("HA state fetch failed")
            return "Home Assistant request failed."

        state = str(data.get("state", "unknown"))
        attrs = data.get("attributes", {})
        if isinstance(attrs, dict):
            friendly = str(attrs.get("friendly_name", entity_id))
        else:
            friendly = entity_id
        return f"{friendly}: {state}"

    async def _call_service(self, domain: str, service: str, entity_id: str) -> str:
        """Call a Home Assistant service."""
        if not self._token:
            return "Home Assistant not configured (HA_TOKEN missing)."

        def _call() -> None:
            resp = requests.post(
                f"{self._url}/api/services/{domain}/{service}",
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type": "application/json",
                },
                json={"entity_id": entity_id},
                timeout=10,
            )
            resp.raise_for_status()

        try:
            await asyncio.to_thread(_call)
        except requests.ConnectionError:
            return f"Could not reach Home Assistant at {self._url}."
        except requests.Timeout:
            return "Home Assistant request timed out."
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else "?"
            return f"Home Assistant error: {status}"
        except Exception:
            log.exception("HA service call failed")
            return "Home Assistant request failed."

        log.info("HA service called: %s.%s on %s", domain, service, entity_id)
        return f"Called {domain}.{service} on {entity_id}."
