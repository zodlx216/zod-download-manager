"""Lightweight Plugin System — loads drop-in Python plugins from plugins/*.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
PLUGINS_DIR = ROOT_DIR / "plugins"


class PluginManager:
    def __init__(self, plugins_dir: Path = PLUGINS_DIR) -> None:
        self.plugins_dir = plugins_dir
        self.plugins: list[dict[str, Any]] = []
        self.reload()

    def reload(self) -> None:
        self.plugins.clear()
        if not self.plugins_dir.is_dir():
            return
        for py_file in sorted(self.plugins_dir.glob("*.py")):
            if py_file.name.startswith("_"):
                continue
            try:
                spec = importlib.util.spec_from_file_location(f"zdm_plugin_{py_file.stem}", py_file)
                if not spec or not spec.loader:
                    continue
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if hasattr(mod, "register"):
                    meta = mod.register()
                    if isinstance(meta, dict) and callable(meta.get("can_handle")) and callable(meta.get("resolve")):
                        meta.setdefault("name", py_file.stem)
                        meta.setdefault("description", "")
                        meta.setdefault("version", "1.0")
                        meta["file"] = py_file.name
                        self.plugins.append(meta)
            except Exception:
                continue

    def list_plugins(self) -> list[dict[str, str]]:
        return [
            {
                "name": str(p["name"]),
                "version": str(p["version"]),
                "description": str(p["description"]),
                "file": str(p["file"]),
            }
            for p in self.plugins
        ]

    def resolve_url(self, url: str) -> dict[str, Any]:
        """Run matching plugins to enrich or transform a URL (returns dict with url, name, headers, mirrors)."""
        for p in self.plugins:
            try:
                if p["can_handle"](url):
                    result = p["resolve"](url)
                    if isinstance(result, dict):
                        return result
            except Exception:
                continue
        return {"url": url}
