"""System-level orchestration: funds, rider recruitment, dispatch and ticks."""

import json
import logging
import os
import random

import globalvar
from order import OrderManager
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "rider_cost": 200,
    "delivery_fee": 50,
    "max_riders": 10,
    "min_speed": 8,
    "max_speed": 12,
    "log_file": "dispatch.log",
}


def load_config_file(path):
    """Load system parameters from a JSON configuration file.

    The file may be a plain object of parameters or a saved state file
    containing a "config" object. Unknown keys are ignored.

    Args:
        path: Path to the JSON file.

    Returns:
        Dict of validated parameters.

    Raises:
        OSError: If the file cannot be read.
        ValueError: If the JSON content is invalid.
    """
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    if isinstance(data.get("config"), dict):
        data = data["config"]
    result = {}
    for key, value in data.items():
        if key not in DEFAULT_CONFIG:
            continue
        default = DEFAULT_CONFIG[key]
        if isinstance(default, int):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"config '{key}' must be an integer")
        elif not isinstance(value, str):
            raise ValueError(f"config '{key}' must be a string")
        result[key] = value
    return result


def init_system(config_path=None):
    """Initialise global state and return a SystemManager.

    Sets system funds, empty rider list, rider id counter, running state and
    simulated time, then builds the manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A configured SystemManager instance.
    """
    overrides = {}
    if config_path and os.path.exists(config_path):
        overrides = load_config_file(config_path)
    config = dict(DEFAULT_CONFIG)
    config.update(overrides)

    globalvar._init()
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    logger.info("system initialised with funds=%s", config["initial_funds"])
    return SystemManager(config)


class SystemManager:
    """Manages funds, riders, orders and the simulation clock."""

    def __init__(self, config=None):
        """Create the manager; global state must already be initialised.

        Args:
            config: Optional parameter overrides.
        """
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current system funds (integer, may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """List of riders currently on duty."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self):
        """Current simulated time."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running", False)

    def shutdown(self):
        """Stop the main loop."""
        globalvar.set_value("running", False)
        logger.info("system shutdown requested")

    def next_rider_id(self):
        """Return a fresh, unique rider id."""
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        return new_id

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_riders(self):
        """Return riders that are idle and hold no orders."""
        return [r for r in self.riders
                if r.state == STATE_IDLE and not r.orders]

    def recruit_rider(self):
        """Recruit a new rider if funds and fleet size allow.

        Returns:
            The new Rider, or None when recruitment is not possible.
        """
        cost = int(self.config["rider_cost"])
        if len(self.riders) >= int(self.config["max_riders"]):
            logger.debug("recruitment skipped: maximum fleet size reached")
            return None
        if self.funds < cost:
            logger.debug("recruitment skipped: insufficient funds")
            return None
        speed = random.randint(int(self.config["min_speed"]),
                               int(self.config["max_speed"]))
        rider = Rider(self.next_rider_id(), speed=speed)
        self.funds = self.funds - cost
        self.riders.append(rider)
        logger.info("recruited rider %d (speed %d); funds now %d",
                    rider.rider_id, rider.speed, self.funds)
        return rider

    def ensure_rider_available(self):
        """Recruit a rider when no idle rider exists.

        Returns:
            True if a new rider was added, otherwise False.
        """
        if self.idle_riders():
            return False
        return self.recruit_rider() is not None

    def dispatch_order(self, order):
        """Recruit if needed, then assign the order to the best rider.

        Args:
            order: Order to dispatch.

        Returns:
            Tuple (rider_or_none, rider_added_flag).
        """
        added = self.ensure_rider_available()
        rider = self.order_manager.assign(order)
        if rider is None:
            logger.debug("order %d remains pending", order.id)
        return rider, added

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Retries pending orders, moves every rider once, then settles
        completed orders. Errors in one rider are logged and do not stop
        the others (error recovery).
        """
        globalvar.set_value("tick", self.current_tick + 1)
        self._retry_pending_orders()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep the simulation alive
                logger.exception("rider %s failed during tick", rider.rider_id)
        self.order_manager.settle_completed(int(self.config["delivery_fee"]))

    def _retry_pending_orders(self):
        """Try to dispatch orders that could not be assigned earlier."""
        for order in self.order_manager.pending_orders():
            rider, _ = self.dispatch_order(order)
            if rider is None:
                break

    def has_active_orders(self):
        """Return True when any order has not yet been completed."""
        return bool(self.order_manager.active_orders())

    def run_until_idle(self, max_ticks=10000):
        """Tick until all orders are completed or ``max_ticks`` is reached.

        Args:
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.
        """
        ran = 0
        while self.has_active_orders() and ran < max_ticks:
            self.tick()
            ran += 1
        return ran

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path):
        """Write configuration, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        state = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.current_tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)
        logger.info("state saved to %s", path)
        return path
