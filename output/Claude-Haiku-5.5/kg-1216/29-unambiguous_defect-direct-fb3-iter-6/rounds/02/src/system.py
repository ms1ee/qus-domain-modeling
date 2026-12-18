"""System initialisation, fund management, rider recruitment and ticks."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order_model import GRID_SIZE, Order
from rider import STATE_IDLE, STATE_NAMES, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 5000,
    "rider_cost": 300,
    "max_riders": 20,
}


def init_system() -> "SystemManager":
    """Initialise global state with default values.

    Sets the funds, an empty rider list, the rider ID counter at 0, the
    running flag to True, and the tick counter at 0.

    Returns:
        A SystemManager facade over the initialised state.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    globalvar.set_value("config", config)
    globalvar.set_value("funds", config["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    Order.reset_ids()
    logger.info("system initialised with funds=%s", config["initial_funds"])
    return SystemManager()


def apply_config(config: Dict[str, Any]) -> None:
    """Apply system parameters from a configuration dictionary.

    Only the keys in ``DEFAULT_CONFIG`` are used. Other keys are ignored.
    ``initial_funds`` changes the current funds only before the first tick.

    Raises:
        ValueError: If a parameter is not a non-negative integer.
    """
    current = dict(globalvar.get_value("config") or DEFAULT_CONFIG)
    for key in DEFAULT_CONFIG:
        if key not in config:
            continue
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"config '{key}' must be a non-negative integer")
        current[key] = value
    globalvar.set_value("config", current)
    if "initial_funds" in config and globalvar.get_value("tick", 0) == 0:
        globalvar.set_value("funds", current["initial_funds"])


def load_config(path: Optional[str]) -> Dict[str, Any]:
    """Load a JSON configuration file.

    Returns an empty dictionary when the file is missing, unreadable or not
    a JSON object. Errors are logged and do not stop the program.
    """
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.warning("config %s must contain a JSON object", path)
        return {}
    return data


class SystemManager:
    """Facade for system funds, riders, configuration and simulated time."""

    # ------------------------------------------------------------------
    # Funds
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    def add_funds(self, amount: int) -> None:
        """Add ``amount`` (negative values deduct) to the fund balance."""
        globalvar.set_value("funds", self.funds + int(amount))

    # ------------------------------------------------------------------
    # Riders
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def rider_count(self) -> int:
        """Number of riders currently in the system."""
        return len(self.riders)

    @property
    def config(self) -> Dict[str, int]:
        """Current system parameters."""
        return globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    def can_recruit(self) -> bool:
        """Return True when funds allow and the rider cap is not reached."""
        return (
            self.rider_count < self.config["max_riders"]
            and self.funds >= self.config["rider_cost"]
        )

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds and capacity allow.

        The rider cost is deducted from the funds. IDs are auto-incremented
        from the rider ID counter.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.add_funds(-self.config["rider_cost"])
        self.riders.append(rider)
        logger.info("recruited rider %s; funds now %s", counter, self.funds)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.state != STATE_IDLE or rider.orders:
            return False
        self.riders.remove(rider)
        logger.info("removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------------
    # Lifecycle and time
    # ------------------------------------------------------------------
    def is_running(self) -> bool:
        """Return the main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def tick(self) -> int:
        """Advance simulated time by one tick and move every rider.

        An exception raised by one rider is logged and the rider is
        recovered, so the other riders keep running.

        Returns:
            The new tick value.
        """
        if not self.is_running():
            return self.current_tick
        globalvar.set_value("tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recover from any rider error
                logger.exception("error while moving rider %s", rider.rider_id)
                rider.recover()
        return self.current_tick

    # ------------------------------------------------------------------
    # Checks and persistence
    # ------------------------------------------------------------------
    def consistency_issues(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if none)."""
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                issues.append(f"rider #{rider.rider_id} has invalid state")
            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(
                    f"rider #{rider.rider_id} is "
                    f"{rider.state_name} without orders"
                )
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} is held by rider "
                        f"#{rider.rider_id} but assigned to {order.rider_id}"
                    )
            if not (0 <= rider.x <= GRID_SIZE and 0 <= rider.y <= GRID_SIZE):
                issues.append(f"rider #{rider.rider_id} is out of bounds")
        if self.funds < 0:
            issues.append("system funds are negative")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return the full simulation state as a JSON-serialisable dict."""
        return {
            "parameters": dict(self.config),
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [
                order.to_dict() for order in globalvar.get_value("orders", [])
            ],
        }

    def save_snapshot(self, path: str) -> str:
        """Write the simulation state to a JSON file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("snapshot saved to %s", path)
        return path
