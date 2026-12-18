"""System state management: start-up, recruitment, ticking and persistence."""

import json
import logging
import os

import config
import globalvar
from rider import Rider

logger = logging.getLogger("dispatch.system")


def init_system():
    """Initialise global variables to their start-up values.

    Sets an empty rider list, rider id counter 0, running state True,
    initial funds, tick 0 and an empty order list.
    """
    globalvar._init()
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", config.INITIAL_FUNDS)


def load_config(path=None):
    """Load system parameter overrides from a JSON file.

    Only upper-case names that already exist in ``config`` are updated and
    the value type must match the default.

    Args:
        path: Path to the JSON file. Defaults to ``config.CONFIG_FILE``.

    Returns:
        True if the file was read, False otherwise.
    """
    path = path or config.CONFIG_FILE
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Could not read configuration %s: %s", path, exc)
        return False
    if not isinstance(data, dict):
        logger.error("Configuration %s must contain a JSON object", path)
        return False
    for key, value in data.items():
        if not key.isupper() or not hasattr(config, key):
            logger.warning("Ignoring unknown configuration key %s", key)
            continue
        current = getattr(config, key)
        if isinstance(current, tuple) and isinstance(value, list):
            value = tuple(value)
        if type(value) is not type(current):
            logger.warning("Configuration key %s has the wrong type; ignored", key)
            continue
        setattr(config, key, value)
    logger.info("Configuration loaded from %s", path)
    return True


class SystemManager:
    """Manages funds, riders and the simulation clock.

    Attributes:
        order_manager: OrderManager used to retry pending orders on each tick.
    """

    def __init__(self, order_manager=None):
        """Initialise the system and attach an optional order manager.

        Args:
            order_manager: OrderManager instance or None.
        """
        init_system()
        self.order_manager = order_manager

    @property
    def funds(self):
        """Current system fund balance."""
        return globalvar.get_value("funds")

    @property
    def riders(self):
        """List of all riders."""
        return globalvar.get_value("riders")

    @property
    def tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick")

    def _set_funds(self, value):
        globalvar.set_value("funds", int(value))

    def add_funds(self, amount):
        """Add an integer amount (may be negative) to the funds.

        Args:
            amount: Integer amount.

        Raises:
            TypeError: If amount is not an integer.
        """
        if isinstance(amount, bool) or not isinstance(amount, int):
            raise TypeError("amount must be an integer")
        self._set_funds(self.funds + amount)

    def create_rider(self):
        """Create a new idle rider with an auto-incremented id.

        Returns:
            The new Rider.
        """
        rider_id = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        logger.info("Recruited new rider R%s", rider_id)
        return rider

    def try_recruit(self):
        """Recruit a rider if funds are at least the recruitment threshold.

        Returns:
            True if a rider was added, False otherwise.
        """
        if self.funds >= config.RECRUIT_THRESHOLD:
            self._set_funds(self.funds - config.RECRUIT_COST)
            self.create_rider()
            return True
        return False

    def tick_once(self):
        """Advance the simulation by one tick.

        Order of operations: advance the clock, check recruitment, retry
        pending orders, move every rider, settle completed deliveries and
        run consistency checks.

        Returns:
            List of Orders completed during this tick.
        """
        globalvar.set_value("tick", self.tick + 1)
        self.try_recruit()
        if self.order_manager is not None:
            self.order_manager.retry_pending()
        completed = []
        for rider in list(self.riders):
            others = {other.position for other in self.riders if other is not rider}
            finished = rider.move(others)
            if finished is not None:
                self._settle(finished)
                completed.append(finished)
        self.check_consistency()
        return completed

    def _settle(self, order):
        """Credit the delivery fee and deduct fuel cost for a completed order."""
        income = config.ORDER_FEE - order.distance // config.FUEL_DIVISOR
        self._set_funds(self.funds + income)
        logger.info("Order #%s settled: income=%s funds=%s", order.id, income, self.funds)

    def check_consistency(self):
        """Detect and repair inconsistent rider and order state.

        Returns:
            List of human readable descriptions of the repairs performed.
        """
        fixes = []
        for rider in self.riders:
            active = [o for o in rider.orders if o.status != "completed"]
            if len(active) != len(rider.orders):
                rider.orders[:] = active
                fixes.append(f"R{rider.rider_id}: removed completed orders")
            if rider.state != Rider.IDLE and not rider.orders:
                rider.state = Rider.IDLE
                rider.route = []
                fixes.append(f"R{rider.rider_id}: reset state to idle")
            clamped_x = min(max(rider.x, 0), config.MAP_SIZE)
            clamped_y = min(max(rider.y, 0), config.MAP_SIZE)
            if (clamped_x, clamped_y) != (rider.x, rider.y):
                rider.x, rider.y = clamped_x, clamped_y
                fixes.append(f"R{rider.rider_id}: position clamped to map")
        ids = [rider.rider_id for rider in self.riders]
        if len(set(ids)) != len(ids):
            fixes.append("duplicate rider ids detected")
        for fix in fixes:
            logger.warning("Consistency repair: %s", fix)
        return fixes

    def save_state(self, path=None):
        """Persist system parameters, riders and order history as JSON.

        Args:
            path: Destination file. Defaults to ``config.DATA_FILE``.

        Returns:
            True on success, False if the file could not be written.
        """
        path = path or config.DATA_FILE
        data = {
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "parameters": {
                "MAP_SIZE": config.MAP_SIZE,
                "CELL_SIZE": config.CELL_SIZE,
                "RECRUIT_THRESHOLD": config.RECRUIT_THRESHOLD,
                "RECRUIT_COST": config.RECRUIT_COST,
                "ORDER_FEE": config.ORDER_FEE,
                "DEFAULT_SPEED": config.DEFAULT_SPEED,
                "LOAD_PENALTY": config.LOAD_PENALTY,
            },
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in (globalvar.get_value("orders") or [])],
        }
        temp_path = path + ".tmp"
        try:
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(temp_path, path)
        except (OSError, TypeError, ValueError) as exc:
            logger.error("Failed to save state to %s: %s", path, exc)
            return False
        logger.info("State saved to %s", path)
        return True
