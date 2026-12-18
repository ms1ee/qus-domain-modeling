"""System-level management: funds, rider recruitment, clock and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_value, set_value
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: Dict[str, int] = {
    "recruit_funds_threshold": 300,
    "recruit_cost": 500,
    "max_ticks_per_order": 2000,
}


class SystemManager:
    """Manages funds, the rider fleet, the simulated clock and persistence.

    Global state (funds, riders, counters, running flag) lives in
    :mod:`globalvar`; this class is the single place that mutates it.
    """

    def __init__(self) -> None:
        """Create a manager bound to the current global state."""
        if get_value("settings") is None:
            set_value("settings", dict(DEFAULT_SETTINGS))

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        return get_value("riders")

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(get_value("running", True))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        set_value("running", False)

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(get_value("tick", 0))

    def get_setting(self, key: str) -> int:
        """Return a configurable system parameter.

        Args:
            key: Name of the setting (see DEFAULT_SETTINGS).
        """
        settings = get_value("settings", DEFAULT_SETTINGS)
        return int(settings.get(key, DEFAULT_SETTINGS[key]))

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Identifier to look up.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self) -> List[Rider]:
        """Return all riders whose state is idle."""
        return [r for r in self.riders if r.state == STATE_IDLE]

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def should_recruit(self, pending_count: int) -> bool:
        """Decide whether a new rider should be recruited.

        Recruitment happens when funds are at least the threshold and the
        number of pending orders exceeds the number of idle riders.

        Args:
            pending_count: Number of orders waiting for assignment.
        """
        threshold = self.get_setting("recruit_funds_threshold")
        return self.funds >= threshold and pending_count > len(self.idle_riders())

    def recruit_rider(self) -> Rider:
        """Create a new idle rider and charge the recruitment cost.

        Returns:
            The newly created Rider.
        """
        cost = self.get_setting("recruit_cost")
        new_id = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", new_id)
        self.funds = self.funds - cost
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider %s; funds now %s", new_id, self.funds)
        return rider

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------
    def advance_tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        Returns:
            The new tick value.
        """
        set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed during tick %s", rider.rider_id, self.tick)
        return self.tick

    # ------------------------------------------------------------------
    # Consistency and persistence
    # ------------------------------------------------------------------
    def check_consistency(self) -> List[str]:
        """Verify and repair global state; return descriptions of fixes.

        Returns:
            A list of messages describing any repairs performed.
        """
        issues: List[str] = []
        funds = get_value("funds")
        if not isinstance(funds, int) or isinstance(funds, bool):
            issues.append("funds were corrupted and have been reset to 0")
            set_value("funds", 0)

        riders = self.riders
        seen = set()
        unique: List[Rider] = []
        max_id = 0
        for rider in list(riders):
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id} removed")
                continue
            seen.add(rider.rider_id)
            max_id = max(max_id, rider.rider_id)
            unique.append(rider)
            issues.extend(rider.reconcile())
        riders[:] = unique

        if int(get_value("rider_id_counter", 0)) < max_id:
            issues.append("rider id counter was behind; corrected")
            set_value("rider_id_counter", max_id)
        return issues

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "settings": dict(get_value("settings", DEFAULT_SETTINGS)),
            "funds": self.funds,
            "rider_id_counter": int(get_value("rider_id_counter", 0)),
            "tick": self.tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("System state saved to %s", path)

    def load_settings(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Only keys present in DEFAULT_SETTINGS are accepted.

        Args:
            path: Path of the JSON configuration file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is not a valid settings object.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in configuration file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("Configuration file must contain a JSON object.")

        settings = dict(get_value("settings", DEFAULT_SETTINGS))
        for key in DEFAULT_SETTINGS:
            if key in data:
                value = data[key]
                if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                    raise ValueError(f"Setting '{key}' must be a non-negative integer.")
                settings[key] = value
        set_value("settings", settings)
        logger.info("Loaded settings from %s", path)


def init_system(settings_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return the system manager.

    Sets funds to 1000, an empty rider list, rider ID counter to 0, the
    running flag to True and the clock to tick 0.

    Args:
        settings_path: Optional JSON configuration file overriding defaults.

    Returns:
        A ready-to-use SystemManager.

    Raises:
        OSError, ValueError: If the optional configuration file is invalid.
    """
    globalvar._init()
    set_value("settings", dict(DEFAULT_SETTINGS))
    manager = SystemManager()
    if settings_path:
        manager.load_settings(settings_path)
    set_value("running", True)
    logger.info("System initialised with funds=%s", manager.funds)
    return manager
