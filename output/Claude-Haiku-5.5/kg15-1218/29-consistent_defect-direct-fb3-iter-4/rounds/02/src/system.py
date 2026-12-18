"""System initialisation, funds, rider recruitment and state persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from rider import STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}
CONFIG: Dict[str, int] = dict(DEFAULT_CONFIG)
DEFAULT_SAVE_PATH = "dispatch_state.json"


def load_config(path: str) -> Dict[str, int]:
    """Load system parameters from a JSON configuration file.

    The file may either be a flat object or contain a "parameters" object.
    Unknown or invalid entries are ignored. A missing or broken file leaves
    the defaults in place.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A copy of the effective configuration.
    """
    if not os.path.exists(path):
        return dict(CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not read configuration %s: %s", path, exc)
        return dict(CONFIG)
    if not isinstance(data, dict):
        logger.error("configuration %s must contain a JSON object", path)
        return dict(CONFIG)
    params = data.get("parameters", data)
    if isinstance(params, dict):
        for key in DEFAULT_CONFIG:
            value = params.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                CONFIG[key] = value
    return dict(CONFIG)


def init_system() -> None:
    """Initialise the global system state.

    Sets funds, empty rider list, rider ID counter 0, running flag True,
    tick 0 and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("funds", CONFIG["initial_funds"])
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("system initialised with funds=%s", CONFIG["initial_funds"])


class SystemManager:
    """Manages funds, riders and system state held in the global table."""

    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """List of all riders."""
        return globalvar.get_value("riders", [])

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Main loop running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def _add_funds(self, delta: int) -> None:
        """Add a (possibly negative) amount to system funds.

        Args:
            delta: Amount to add.
        """
        globalvar.set_value("funds", self.funds + delta)

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and deduct the cost.

        Returns:
            The newly created rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self._add_funds(-CONFIG["recruit_cost"])
        logger.info("recruited rider %s; funds now %s", counter, self.funds)
        return rider

    def maybe_recruit(self, pending_count: int, idle_count: int) -> Optional[Rider]:
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Args:
            pending_count: Number of orders waiting for a rider.
            idle_count: Number of idle riders.

        Returns:
            The new rider, or None if no recruitment happened.
        """
        if self.funds >= CONFIG["recruit_threshold"] and pending_count > idle_count:
            return self.create_rider()
        return None

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID or None.

        Args:
            rider_id: Rider identifier.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider from the rider list.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or not rider.is_idle():
            return False
        self.riders.remove(rider)
        logger.info("removed rider %s", rider_id)
        return True

    def idle_count(self) -> int:
        """Return the number of idle riders."""
        return sum(1 for rider in self.riders if rider.is_idle())

    def advance(self, ticks: int = 1) -> None:
        """Advance the simulation clock by the given number of ticks.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(ticks):
            for rider in list(self.riders):
                rider.move()
            globalvar.set_value("tick", self.tick + 1)
        issues = self.check_consistency()
        for issue in issues:
            logger.warning("consistency repaired: %s", issue)

    def check_consistency(self) -> List[str]:
        """Verify rider states against their active orders and repair mismatches.

        Returns:
            Descriptions of the repaired inconsistencies.
        """
        issues: List[str] = []
        for rider in self.riders:
            current = rider.current_order()
            if current is None:
                if rider.state != STATE_IDLE:
                    issues.append(f"rider {rider.rider_id} had state {rider.state} without orders")
                    rider.state = STATE_IDLE
                    rider.special_case = False
            else:
                expected = STATE_DELIVERING if current.status == "delivering" else STATE_PICKING_UP
                if rider.state != expected:
                    issues.append(f"rider {rider.rider_id} state {rider.state} != {expected}")
                    rider.state = expected
        return issues

    def save_state(self, path: str = DEFAULT_SAVE_PATH) -> str:
        """Write parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "parameters": dict(CONFIG),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("state saved to %s", path)
        return path
