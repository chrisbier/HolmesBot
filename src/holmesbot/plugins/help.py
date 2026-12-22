"""Help plugin: show available commands and usage."""

from typing import Any

from holmesbot.plugins import Plugin


class HelpPlugin(Plugin):
    """Plugin that lists available commands.

    Commands:
        help          — list all commands
        help <name>   — show usage for a specific command
        ?             — short form for help
    """

    description = "Show available commands and usage"
    public = True

    def get_command_prefixes(self) -> list[str]:
        return ["help", "?"]

    async def handle_command(self, bot: Any, msg: dict[str, object], args: str) -> str | None:
        # Get the list of registered plugins from the bot
        plugins: list[Any] = getattr(bot, "_plugins", [])

        if not args.strip():
            return self._list_commands(plugins)

        # Show help for a specific command
        target = args.strip().lower()
        for plugin in plugins:
            prefixes = plugin.get_command_prefixes()
            if any(p.lower() == target for p in prefixes):
                return self._plugin_help(plugin)

        return f"No help found for '{args.strip()}'. Try 'help' to see all commands."

    def _list_commands(self, plugins: list[Any]) -> str:
        lines = ["Available commands:", ""]
        for plugin in plugins:
            # Skip the help plugin itself to avoid recursion
            if isinstance(plugin, HelpPlugin):
                continue
            prefixes = plugin.get_command_prefixes()
            desc = getattr(plugin, "description", "") or "(no description)"
            prefix_str = ", ".join(f"`{p}`" for p in prefixes)
            dm = " (DM only)" if getattr(plugin, "dm_only", False) else ""
            lines.append(f"  {prefix_str} — {desc}{dm}")

        lines.append("")
        lines.append("Use 'help <command>' for details.")
        return "\n".join(lines)

    def _plugin_help(self, plugin: Any) -> str:
        prefixes = plugin.get_command_prefixes()
        desc = getattr(plugin, "description", "") or "(no description)"
        doc = plugin.__class__.__doc__ or ""
        prefix_str = ", ".join(f"`{p}`" for p in prefixes)

        lines = [f"{prefix_str} — {desc}"]
        # Include the class docstring (minus the first line which is the summary)
        doc_lines = doc.strip().split("\n")
        if len(doc_lines) > 1:
            lines.append("")
            for line in doc_lines[1:]:
                stripped = line.strip()
                if stripped:
                    lines.append(f"  {stripped}")
        return "\n".join(lines)
