"""System lifecycle, funds management, rider recruitment, and persistence.

:class:`SystemManager` wraps the global store (funds, riders, rider ID counter,
running flag, tick) and provides the simulation clock. :func:`init_system`
prepares the global state for a new session, optionally applying a JSON
configuration file.
"""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from rider import Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_SETTINGS: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 20,
}


def load_config(path: str) -> Dict[str, int]:
    """Load system parameter overrides from a JSON configuration file.

    Only known integer parameters are accepted. Unreadable files produce a
    warning and an empty override set so the system falls back to defaults.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        Dictionary of validated parameter overrides.
    """
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read configuration %s: %s; using defaults", path, exc)
        return {}
    if not isinstance(raw, dict):
        logger.warning("Configuration %s must contain a JSON object; using defaults", path)
        return {}
    overrides: Dict[str, int] = {}
    for key in DEFAULT_SETTINGS:
        if key in raw:
            try:
                overrides[key] = int(raw[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for %s in %s; ignored", key, path)
    return overrides


class SystemManager:
    """Core manager for funds, riders, system state, and the simulation clock."""

    def __init__(self) -> None:
        """Create a manager that operates on the shared global store."""
        self._last_issues: List[str] = []

    # ------------------------------------------------------------------
    # Settings and state accessors
    # ------------------------------------------------------------------
    @property
    def settings(self) -> Dict[str, int]:
        """Active system parameters."""
        stored = get_value("settings") or {}
        merged = dict(DEFAULT_SETTINGS)
        merged.update(stored)
        return merged

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The rider list (dynamic array of Rider objects)."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        set_value("running", False)

    def idle_riders(self) -> List[Rider]:
        """Return riders in the idle state."""
        return [rider for rider in self.riders if rider.state == Rider.IDLE]

    # ------------------------------------------------------------------
    # Rider recruitment
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider at (400, 400) with a unique ID and register it.

        Returns:
            The newly created Rider.
        """
        rider_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id, speed=self.settings["rider_speed"])
        self.riders.append(rider)
        return rider

    def recruit_if_needed(self, pending_count: int) -> Optional[Rider]:
        """Recruit a rider when funds allow and pending orders exceed idle riders.

        Recruitment requires funds of at least ``recruit_min_funds`` and
        ``pending_count > number of idle riders``. The recruitment cost is
        deducted from funds (funds may become negative).

        Args:
            pending_count: Number of orders waiting for assignment.

        Returns:
            The new Rider, or ``None`` when no recruitment happened.
        """
        settings = self.settings
        if self.funds < settings["recruit_min_funds"]:
            return None
        if pending_count <= len(self.idle_riders()):
            return None
        self.funds = self.funds - settings["recruit_cost"]
        rider = self.create_rider()
        logger.info("Recruited rider #%d; funds now %d", rider.rider_id, self.funds)
        return rider

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def advance(self, ticks: int = 1) -> int:
        """Advance the simulation by a number of ticks.

        Each tick increments the clock and moves every rider once.

        Args:
            ticks: Number of ticks to simulate.

        Returns:
            The simulated time after advancing.
        """
        for _ in range(max(0, int(ticks))):
            set_value("tick", self.tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # error recovery: keep other riders running
                    logger.exception("Rider #%d failed to move; state kept", rider.rider_id)
        return self.tick

    # ------------------------------------------------------------------
    # Consistency checks and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Check the global state for inconsistencies.

        Returns:
            List of human-readable issue descriptions (empty when consistent).
        """
        issues: List[str] = []
        riders = self.riders
        ids = [rider.rider_id for rider in riders]
        if len(set(ids)) != len(ids):
            issues.append("duplicate rider IDs detected")
        if ids and max(ids) > int(get_value("rider_id_counter", 0)):
            issues.append("rider ID counter is behind the highest rider ID")
        for rider in riders:
            active = rider.active_orders()
            in_progress = [o for o in active if o.status in ("picking_up", "delivering")]
            if rider.state == Rider.IDLE and in_progress:
                issues.append(f"rider #{rider.rider_id} is idle but has orders in progress")
            if rider.state != Rider.IDLE and not active:
                issues.append(f"rider #{rider.rider_id} is busy without active orders")
            if not (0 <= rider.x <= 800 and 0 <= rider.y <= 800):
                issues.append(f"rider #{rider.rider_id} is outside the map")
        self._last_issues = issues
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-compatible snapshot of the system state.

        Returns:
            Dictionary with settings, funds, tick, riders, and order history.
        """
        return {
            "settings": self.settings,
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (get_value("orders") or [])],
        }

    def save_state(self, path: str) -> None:
        """Persist the system state (parameters, riders, orders) as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("System state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter 0, running state
    True, and tick 0. An optional JSON configuration overrides system parameters.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    settings: Dict[str, int] = dict(DEFAULT_SETTINGS)
    if config_path:
        settings.update(load_config(config_path))
    set_value("settings", settings)
    set_value("funds", int(settings["initial_funds"]))
    return SystemManager()
