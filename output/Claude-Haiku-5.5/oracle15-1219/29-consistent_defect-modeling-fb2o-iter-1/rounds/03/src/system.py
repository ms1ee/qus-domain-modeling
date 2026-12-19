"""System-level orchestration: funds, riders, simulated time and persistence."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, int] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "max_ticks_per_order": 1000,
}

DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def load_config(path: Optional[str] = None) -> Dict[str, int]:
    """Load system parameters from a JSON file, falling back to defaults.

    Only keys known to ``DEFAULT_CONFIG`` are accepted. Missing or invalid
    files are logged and the defaults are used.

    Args:
        path: Path to the JSON configuration file. Defaults to ``src/config.json``.

    Returns:
        Effective configuration dictionary.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or DEFAULT_CONFIG_PATH
    if not os.path.exists(path):
        return config
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("configuration root must be an object")
        for key, value in data.items():
            if key in DEFAULT_CONFIG:
                config[key] = int(value)
            else:
                logger.warning("Ignoring unknown config key '%s'", key)
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Could not load config %s: %s; using defaults", path, exc)
        config = dict(DEFAULT_CONFIG)
    return config


def init_system(config: Optional[Dict[str, int]] = None) -> Dict[str, int]:
    """Reset global state and set initial values.

    Args:
        config: Configuration to use. If None, the default config file is loaded.

    Returns:
        The effective configuration dictionary.
    """
    cfg = config if config is not None else load_config()
    globalvar._init()
    globalvar.set_value("funds", int(cfg["initial_funds"]))
    return cfg


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Each call to :meth:`tick` advances simulated time by one unit and moves
    every rider once.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise global state, configuration and the order manager.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        self.config: Dict[str, int] = load_config(config_path)
        init_system(self.config)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """System funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0))

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and have no active orders."""
        return [r for r in self.riders if r.state == STATE_IDLE and not r.active_orders()]

    def create_rider(self) -> Rider:
        """Create and register a new rider with a unique ID.

        Returns:
            The newly created Rider.
        """
        new_id = self.rider_id_counter + 1
        self.rider_id_counter = new_id
        rider = Rider(new_id, created_tick=self.current_tick,
                      speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        logger.info("Rider R%d recruited at tick %d", new_id, self.current_tick)
        return rider

    def maybe_recruit(self) -> Optional[Rider]:
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Recruitment costs ``recruit_cost`` from system funds.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        pending = len(self.order_manager.pending_orders())
        idle = len(self.idle_riders())
        if self.funds >= int(self.config["recruit_min_funds"]) and pending > idle:
            self.funds = self.funds - int(self.config["recruit_cost"])
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_x: int, res_y: int, cus_x: int,
                     cus_y: int) -> Tuple[Order, Optional[Rider], Optional[Rider]]:
        """Create an order, recruit if needed and assign it.

        Args:
            res_x, res_y: Restaurant coordinates.
            cus_x, cus_y: Customer coordinates.

        Returns:
            Tuple ``(order, assigned_rider, new_rider)``. ``assigned_rider`` is
            None when no rider could be assigned (the order stays pending);
            ``new_rider`` is the recruited rider or None.
        """
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y,
                                                tick=self.current_tick)
        new_rider = self.maybe_recruit()
        assigned = self.order_manager.assign_order(order, self.current_tick)
        if assigned is None:
            logger.warning("Order %d remains pending: no rider available", order.id)
        return order, assigned, new_rider

    # ------------------------------------------------------------------
    # Simulation loop
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance simulated time by one unit.

        Steps performed:
            1. Increment the clock.
            2. Try to recruit riders and assign any still-pending orders.
            3. Move every rider once, passing the positions of the others
               for conflict avoidance. Errors are contained per rider and
               the rider is reset to a safe state.
        """
        self.current_tick = self.current_tick + 1
        now = self.current_tick

        self.maybe_recruit()
        for order in self.order_manager.pending_orders():
            if self.order_manager.assign_order(order, now) is None:
                break

        riders = list(self.riders)
        for rider in riders:
            others = [(o.x, o.y) for o in riders if o is not rider]
            try:
                rider.move(tick=now, occupied=others)
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider R%d failed during tick %d; resetting movement",
                                 rider.rider_id, now)
                rider.path = []
                rider.wait_ticks = 0

    def run_ticks(self, count: int) -> None:
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to run.
        """
        for _ in range(max(0, int(count))):
            self.tick()

    def run_until_completed(self, order: Order, max_ticks: Optional[int] = None) -> bool:
        """Run ticks until ``order`` is delivered or the tick limit is reached.

        Args:
            order: Order to wait for.
            max_ticks: Maximum ticks to run (defaults to config value).

        Returns:
            True if the order was completed.
        """
        limit = int(max_ticks if max_ticks is not None else self.config["max_ticks_per_order"])
        for _ in range(limit):
            if order.status == "completed":
                return True
            self.tick()
        return order.status == "completed"

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [r.to_dict() for r in self.riders],
            "orders": self.order_manager.history(),
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)
