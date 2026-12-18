"""System management: funds, rider recruitment, simulation tick and persistence.

The SystemManager is a facade over the global store. It owns the funds, the
rider list, the rider ID counter, the running flag and the simulated clock.
JSON persistence stores system parameters, riders and order history.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from globalvar import DEFAULT_CONFIG
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def _read_config_file(path: str) -> Dict[str, Any]:
    """Read configuration overrides from a JSON file.

    Unknown keys are ignored. A missing or malformed file yields no overrides.

    Args:
        path: Path to the JSON configuration file.

    Returns:
        A dictionary of recognised configuration overrides.
    """
    if not os.path.isfile(path):
        logger.info("Configuration file %s not found; using defaults", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return {}
    return {k: v for k, v in data.items() if k in DEFAULT_CONFIG}


def init_system(config_path: Optional[str] = None) -> "SystemManager":
    """Initialise global variables and return the system manager.

    Sets the funds to the configured initial amount, an empty rider list,
    the rider ID counter to 0, the running flag to True and the time to 0.

    Args:
        config_path: Optional JSON file with configuration overrides.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    if config_path:
        config.update(_read_config_file(config_path))
    globalvar.set_value("config", config)
    globalvar.set_value("funds", int(config["initial_funds"]))
    logger.info("System initialised with funds %s", config["initial_funds"])
    return SystemManager()


def recruit_rider() -> Optional[Rider]:
    """Recruit a new rider if funds and the rider cap allow it.

    The recruitment cost is deducted from the system funds and a new rider
    is appended to the rider list. The new ID is always greater than the
    global counter and than every existing rider ID, so IDs stay unique even
    when riders were created outside the recruitment path.

    Returns:
        The new Rider, or None if recruitment is not possible.
    """
    riders: List[Rider] = globalvar.get_value("riders")
    if len(riders) >= int(globalvar.config_value("max_riders")):
        logger.info("Rider cap reached; no recruitment")
        return None
    cost = int(globalvar.config_value("rider_cost"))
    funds = int(globalvar.get_value("funds", 0))
    if funds < cost:
        logger.info("Insufficient funds (%d < %d) for recruitment", funds, cost)
        return None
    globalvar.set_value("funds", funds - cost)
    counter = int(globalvar.get_value("rider_id_counter", 0))
    existing_max = max((r.rider_id for r in riders), default=0)
    rider_id = max(counter, existing_max) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    rider = Rider(rider_id)
    riders.append(rider)
    logger.info("Recruited rider %d", rider_id)
    return rider


class SystemManager:
    """Facade over the global system state and the simulation clock."""

    @property
    def funds(self) -> int:
        """Return the current system fund balance."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        """Set the system fund balance.

        Args:
            value: New integer balance; may be negative.
        """
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Return the list of riders."""
        return globalvar.get_value("riders")

    @property
    def time(self) -> int:
        """Return the simulated time in ticks."""
        return globalvar.current_tick()

    @property
    def running(self) -> bool:
        """Return the main loop running flag."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a rider if possible.

        Returns:
            The new Rider or None.
        """
        return recruit_rider()

    def tick(self, count: int = 1) -> List[Tuple[int, Dict[str, Any]]]:
        """Advance the simulation by ``count`` ticks.

        Each tick increments the clock, charges per-rider upkeep and moves
        every rider once.

        Args:
            count: Number of ticks to simulate (at least 1).

        Returns:
            A list of (rider_id, log_entry) tuples generated during the run.

        Raises:
            ValueError: If ``count`` is less than 1.
        """
        if count < 1:
            raise ValueError("Tick count must be at least 1")
        events: List[Tuple[int, Dict[str, Any]]] = []
        upkeep_rate = int(globalvar.config_value("rider_upkeep_per_tick"))
        for _ in range(count):
            globalvar.set_value("time", globalvar.current_tick() + 1)
            riders = self.riders
            self.funds = self.funds - upkeep_rate * len(riders)
            for rider in riders:
                before = len(rider.log)
                rider.move()
                events.extend((rider.rider_id, entry)
                              for entry in rider.log[before:])
        return events

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-compatible snapshot of the whole system.

        Returns:
            Dictionary with config, funds, time, counters, riders and orders.
        """
        return {
            "config": globalvar.get_value("config"),
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict()
                       for order in globalvar.get_value("orders", [])],
        }

    def save(self, path: Optional[str] = None) -> str:
        """Persist the system snapshot to a JSON file.

        Args:
            path: Destination file; defaults to the configured state file.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        target = path or globalvar.config_value("state_file")
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", target)
        return target

    def load(self, path: Optional[str] = None) -> None:
        """Restore the system state from a JSON snapshot.

        Args:
            path: Source file; defaults to the configured state file.

        Raises:
            ValueError: If the file is missing, unreadable or malformed.
        """
        source = path or globalvar.config_value("state_file")
        try:
            with open(source, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except OSError as exc:
            raise ValueError(f"Cannot read state file {source}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"State file {source} is not valid JSON") from exc
        try:
            config = dict(DEFAULT_CONFIG)
            config.update({k: v for k, v in data.get("config", {}).items()
                           if k in DEFAULT_CONFIG})
            orders = [Order.from_dict(d) for d in data.get("orders", [])]
            by_id = {order.id: order for order in orders}
            riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
            funds = int(data["funds"])
            time_value = int(data["time"])
            rider_counter = int(data["rider_id_counter"])
            order_counter = int(data["order_counter"])
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"State file {source} is malformed: {exc}") from exc
        globalvar.set_value("config", config)
        globalvar.set_value("funds", funds)
        globalvar.set_value("time", time_value)
        globalvar.set_value("rider_id_counter", rider_counter)
        globalvar.set_value("order_counter", order_counter)
        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("running", True)
        logger.info("State loaded from %s", source)
