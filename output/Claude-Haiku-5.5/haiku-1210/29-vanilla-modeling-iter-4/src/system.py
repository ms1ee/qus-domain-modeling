"""System management: funds, rider recruitment, the simulation tick and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_CREATED
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP, Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
    "state_file": "dispatch_state.json",
}

_NUMERIC_KEYS = ("initial_funds", "recruit_cost", "recruit_threshold", "rider_speed")


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """Load system parameters from a JSON configuration file.

    Missing, unreadable or malformed files fall back to the defaults with a
    logged warning, so the system always starts.

    Args:
        path: Path to the JSON configuration file, or None for defaults.

    Returns:
        A dictionary containing every key of DEFAULT_CONFIG.
    """
    config = dict(DEFAULT_CONFIG)
    if path is None:
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("Configuration file %s not found; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot read configuration %s (%s); using defaults", path, exc)
        return config
    if not isinstance(data, dict):
        logger.warning("Configuration %s is not a JSON object; using defaults", path)
        return config
    for key in DEFAULT_CONFIG:
        if key not in data:
            continue
        if key in _NUMERIC_KEYS:
            try:
                config[key] = int(data[key])
            except (TypeError, ValueError):
                logger.warning("Invalid value for %s; keeping default", key)
        else:
            config[key] = str(data[key])
    return config


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulated clock.

    Attributes:
        funds: System funds (integer, may become negative).
        rider_id_counter: Last issued rider identifier.
        is_running: Main-loop control flag.
        current_tick: Number of ticks simulated so far.
        riders: Active rider list.
        order_manager: Owner of all orders.
        config: Effective configuration values.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise the system with the given (or default) configuration."""
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.funds = int(self.config["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.riders: List[Rider] = []
        self.order_manager = OrderManager()
        self.recruit_cost = int(self.config["recruit_cost"])
        self.recruit_threshold = int(self.config["recruit_threshold"])
        self.rider_speed = int(self.config["rider_speed"])
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("current_tick", self.current_tick)

    def idle_rider_count(self) -> int:
        """Return the number of riders with state idle and no orders."""
        return sum(1 for r in self.riders if r.state == STATE_IDLE and not r.orders)

    def should_recruit(self) -> bool:
        """Return True when funds allow recruitment and pending orders exceed idle riders."""
        pending = len(self.order_manager.pending_orders())
        return self.funds >= self.recruit_threshold and pending > self.idle_rider_count()

    def recruit_rider(self) -> Rider:
        """Create a new rider, deduct the recruitment cost and register it."""
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter, self.rider_speed)
        self.riders.append(rider)
        self.funds -= self.recruit_cost
        logger.info("Recruited rider #%d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def try_recruit(self) -> Optional[Rider]:
        """Recruit one rider if the recruitment rule is satisfied."""
        if not self.should_recruit():
            return None
        return self.recruit_rider()

    def dispatch_order(
        self, res_pos: Tuple[int, int], cus_pos: Tuple[int, int]
    ) -> Tuple[Order, Optional[Rider], bool]:
        """Create an order and assign it to the best rider.

        Args:
            res_pos: Restaurant raw coordinates.
            cus_pos: Customer raw coordinates.

        Returns:
            A tuple ``(order, rider_or_none, new_rider_added)``. If no rider
            can be found the order stays queued and the rider is None.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        recruited = self.try_recruit() is not None
        rider = self.order_manager.assign_best(order)
        if rider is None and not recruited:
            recruited = self.try_recruit() is not None
            rider = self.order_manager.assign_best(order)
        return order, rider, recruited

    def tick(self) -> List[Dict[str, Any]]:
        """Advance the simulation by one tick.

        Queued orders are assigned first, then every rider moves. Exceptions
        raised by a rider are logged and the rider is recovered so one failure
        does not stop the simulation.

        Returns:
            All log entries generated during this tick.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        self._assign_queued_orders()
        events: List[Dict[str, Any]] = []
        for rider in list(self.riders):
            try:
                events.extend(rider.move())
            except Exception:  # noqa: BLE001 - recovery is intentional
                logger.exception("Rider #%d failed at tick %d", rider.rider_id, self.current_tick)
                rider.recover()
        self.order_manager.archive_completed()
        return events

    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty when healthy)."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("Duplicate rider identifiers detected")
        known = set(ids)
        for rider in self.riders:
            if rider.state == STATE_IDLE and any(
                o.status in (STATUS_PICKING_UP, STATUS_DELIVERING) for o in rider.orders
            ):
                issues.append(f"Rider #{rider.rider_id} is idle but serving an order")
            if rider.state != STATE_IDLE and rider.current_order is None:
                issues.append(f"Rider #{rider.rider_id} is busy without a current order")
        for order in self.order_manager.orders:
            if order.rider_id is not None and order.rider_id not in known:
                issues.append(f"Order #{order.id} references missing rider #{order.rider_id}")
            if order.status == STATUS_COMPLETED:
                issues.append(f"Order #{order.id} is completed but not archived")
        return issues

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }

    def save_state(self, path: Optional[str] = None) -> str:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file. Defaults to the configured state file.

        Returns:
            The path that was written.
        """
        target = path or str(self.config["state_file"])
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", target)
        return target

    def _assign_queued_orders(self) -> None:
        """Try to assign every queued order, recruiting riders when allowed."""
        for order in self.order_manager.queued_orders():
            rider = self.order_manager.assign_best(order)
            if rider is None and self.try_recruit() is not None:
                rider = self.order_manager.assign_best(order)
            if rider is None:
                break


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and create the SystemManager.

    Resets the global variable store, loads the configuration and registers
    the manager under the "system" key.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    manager = SystemManager(config)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
