"""
PolicyLoader — loads YAML policy files with optional hot-reload.

Usage:
    loader = PolicyLoader("policies")
    policies = loader.load_all()          # cached read
    policies = loader.load_all(reload=True)  # force reload
"""

import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore


class PolicyLoader:
    """Load policy YAML files from a directory, with optional caching."""

    SUPPORTED_NAMES = (
        "approval_policy.yaml",
        "routing_policy.yaml",
        "severity_policy.yaml",
        "risk_policy.yaml",
        "reply_policy.yaml",
    )

    def __init__(self, policies_dir: Optional[str] = None):
        if policies_dir is None:
            # default: sibling to this file at ../../policies
            here = Path(__file__).resolve().parent
            policies_dir = str(here.parent.parent / "policies")
        self._dir = Path(policies_dir)
        self._cache: Dict[str, Any] = {}
        self._mtime: Dict[str, float] = {}

    def _file_path(self, name: str) -> Path:
        return self._dir / name

    def _read_yaml(self, path: Path) -> Any:
        if yaml is None:
            raise RuntimeError("PyYAML is required to load policies. Install with: pip install pyyaml")
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)

    def load(self, name: str, reload: bool = False) -> Any:
        """Load a single policy file by name (e.g. 'routing_policy.yaml')."""
        path = self._file_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Policy file not found: {path}")

        current_mtime = os.path.getmtime(path)
        if not reload and name in self._cache:
            if self._mtime.get(name) == current_mtime:
                return self._cache[name]

        data = self._read_yaml(path)
        self._cache[name] = data
        self._mtime[name] = current_mtime
        return data

    def load_all(self, reload: bool = False) -> Dict[str, Any]:
        """Load all known policy files into a dict keyed by policy name (without .yaml)."""
        result: Dict[str, Any] = {}
        for name in self.SUPPORTED_NAMES:
            try:
                data = self.load(name, reload=reload)
                key = name.replace(".yaml", "")
                result[key] = data
            except FileNotFoundError:
                # it's ok if some policies are missing; engine will handle gracefully
                continue
        return result

    def get_mtime(self, name: str) -> Optional[float]:
        """Return the last-known mtime for a cached policy file, or None."""
        return self._mtime.get(name)

    def invalidate(self, name: Optional[str] = None) -> None:
        """Drop cached policy(s). Pass None to clear everything."""
        if name is None:
            self._cache.clear()
            self._mtime.clear()
        else:
            self._cache.pop(name, None)
            self._mtime.pop(name, None)
