"""System management: funds, rider recruitment, time progression and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from globalvar import get_tick, get_value, set_value
from rider import IDLE, Rider

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG_FILE = "config.json"
CONFIGURABLE_KEYS = (
    "initial_funds",
    "recruitment_cost",
    "max_riders",
    "min_speed",
    "max_speed",
    "recruit_distance_threshold",
    "state_file",
)


def load_config(path: str) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to a JSON object containing parameter overrides.

    Returns:
        Dictionary of the parameters that were applied.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the content is not a valid configuration.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    applied: Dict[str, Any] = {}
    for key in CONFIGURABLE_KEYS:
        if key not in data:
            continue
        value = data[key] if key == "state_file" else int(data[key])
        set_value(key, value)
        applied[key] = value
    if "initial_funds" in applied:
        set_value("funds", applied["initial_funds"])
    return applied


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global state and return the system manager.

    Resets the global variables, applies the optional configuration file
    (or ``config.json`` in the working directory when present), and
    sets the initial system funds.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A SystemManager bound to the global state.
    """
    globalvar._init()
    path = config_path
    if path is None and os.path.exists(DEFAULT_CONFIG_FILE):
        path = DEFAULT_CONFIG_FILE
    if path:
        try:
            load_config(path)
        except (OSError, ValueError) as exc:
            LOGGER.warning("Could not load configuration %s: %s", path, exc)
    set_value("funds", int(get_value("initial_funds", 1000)))
    LOGGER.info("System initialised with funds=%s", get_value("funds"))
    return SystemManager()


class SystemManager:
    """Core manager for funds, the rider list, the tick loop and persistence."""

    def __init__(self) -> None:
        """Bind to the global state, creating missing containers if needed."""
        if get_value("riders") is None:
            set_value("riders", [])
        if get_value("orders") is None:
            set_value("orders", [])

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return get_value("riders")

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return get_tick()

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(get_value("is_running", True))

    @property
    def recruitment_cost(self) -> int:
        """Fixed cost deducted for each recruited rider."""
        return int(get_value("recruitment_cost", 100))

    @property
    def max_riders(self) -> int:
        """Maximum number of riders the system may employ."""
        return int(get_value("max_riders", 50))

    @property
    def recruit_distance_threshold(self) -> int:
        """Assignment cost above which a new rider is recruited."""
        return int(get_value("recruit_distance_threshold", 300))

    def adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the system funds."""
        set_value("funds", self.funds + int(delta))

    def can_afford_recruit(self) -> bool:
        """Return True when funds cover the recruitment cost."""
        return self.funds >= self.recruitment_cost

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        set_value("is_running", False)

    def next_rider_id(self) -> int:
        """Increment the rider ID counter and return the new unique ID."""
        counter = int(get_value("rider_id_counter", 0)) + 1
        set_value("rider_id_counter", counter)
        return counter

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            The newly created Rider.
        """
        self.adjust_funds(-self.recruitment_cost)
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s (funds=%s)", rider.rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders from the system.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state == IDLE and not rider.orders:
                    self.riders.remove(rider)
                    return True
                return False
        return False

    def advance_tick(self, ticks: int = 1) -> None:
        """Advance the simulation clock and move every rider.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(max(0, int(ticks))):
            set_value("current_tick", get_tick() + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # pragma: no cover - defensive recovery
                    LOGGER.exception("Rider %s failed during tick; recovering", rider.rider_id)
                    rider.state = IDLE if not rider.orders else rider.state

    def export_state(self, path: Optional[str] = None) -> str:
        """Persist funds, riders and order history to a JSON file.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or str(get_value("state_file", "state.json"))
        data = {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in get_value("orders", [])],
        }
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("State exported to %s", target)
        return target
