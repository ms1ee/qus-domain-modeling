"""System management: funds, rider recruitment, simulation tick and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from rider import IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruitment_cost": 100,
    "max_riders": 10,
    "order_fee": 30,
}


def load_config(path: Optional[str]) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Path to a JSON configuration file, or None for defaults.

    Returns:
        A dictionary containing every key of ``DEFAULT_CONFIG``.
    """
    config = dict(DEFAULT_CONFIG)
    if not path:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("config file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read config %s: %s; using defaults", path, exc)
        return config
    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                config[key] = value
    return config


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulated clock.

    All mutable state lives in the ``globalvar`` store so that riders and
    orders can access it. This class exposes it through properties.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialize system parameters, empty rider list and order manager.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        self.config = load_config(config_path)
        globalvar._init()
        globalvar.set_value("funds", self.config["initial_funds"])
        globalvar.set_value("recruitment_cost", self.config["recruitment_cost"])
        globalvar.set_value("max_riders", self.config["max_riders"])
        globalvar.set_value("order_fee", self.config["order_fee"])
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last assigned rider identifier."""
        return globalvar.get_value("rider_id_counter", 0)

    @property
    def running_state(self) -> bool:
        """True while the main loop should keep running."""
        return globalvar.get_value("running_state", True)

    @running_state.setter
    def running_state(self, value: bool) -> None:
        globalvar.set_value("running_state", bool(value))

    @property
    def recruitment_cost(self) -> int:
        """Cost deducted for each recruited rider."""
        return globalvar.get_value("recruitment_cost", 100)

    @property
    def max_riders(self) -> int:
        """Maximum number of concurrent riders."""
        return globalvar.get_value("max_riders", 10)

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return globalvar.get_value("time", 0)

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        return globalvar.get_value("riders")

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds and capacity allow.

        Returns:
            The new rider, or None if funds or capacity are insufficient.
        """
        if self.funds < self.recruitment_cost:
            logger.info("recruitment skipped: insufficient funds")
            return None
        if len(self.riders) >= self.max_riders:
            logger.info("recruitment skipped: rider capacity reached")
            return None
        self.funds = self.funds - self.recruitment_cost
        counter = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("recruited rider %d", counter)
        return rider

    def ensure_rider_for_order(self) -> bool:
        """Recruit a rider when no idle rider is available.

        Returns:
            True if a new rider was added, otherwise False.
        """
        if any(not rider.orders for rider in self.riders):
            return False
        return self.recruit_rider() is not None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != IDLE or rider.orders:
                    return False
                self.riders.remove(rider)
                logger.info("removed rider %d", rider_id)
                return True
        return False

    def step(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves once. Exceptions raised by a rider are logged and
        the rider is recovered so the simulation continues.

        Returns:
            Number of orders completed during this tick.
        """
        before = len(self.order_manager.completed_orders())
        globalvar.set_value("time", self.simulated_time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - error recovery by design
                logger.exception("error while moving rider %d", rider.rider_id)
                rider.recover()
        return len(self.order_manager.completed_orders()) - before

    def check_consistency(self) -> List[str]:
        """Check internal invariants and report any inconsistencies.

        Returns:
            A list of human-readable problem descriptions (empty if healthy).
        """
        problems: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} listed under rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}"
                    )
        return problems

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the whole system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("state saved to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Create and initialize the system.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized ``SystemManager``.
    """
    system = SystemManager(config_path)
    logger.info("system initialized with funds=%d", system.funds)
    return system
