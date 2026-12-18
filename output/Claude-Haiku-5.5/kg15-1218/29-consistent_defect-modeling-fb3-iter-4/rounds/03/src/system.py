"""System manager: funds, rider pool, simulated time and persistence."""

import json
import logging
import os

import globalvar
from order import OrderManager
from order_model import MAP_SIZE
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_threshold": 300,
    "recruit_cost": 500,
}


class SystemManager:
    """Core manager for funds, riders, orders and simulated time.

    Attributes:
        config (dict): Effective system parameters.
        funds (int): Current system funds (may become negative).
        riders (list[Rider]): Rider pool.
        rider_id_counter (int): Last issued rider identifier.
        is_running (bool): Main loop control flag.
        current_tick (int): Simulated time.
        order_manager (OrderManager): Order creation and assignment.
    """

    def __init__(self, config=None):
        """Create the system with default or overridden parameters.

        Args:
            config (dict | None): Overrides for ``DEFAULT_CONFIG`` keys.
        """
        cfg = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        self.config = cfg
        self.funds = int(cfg["initial_funds"])
        self.riders = []
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("current_tick", 0)

    # ------------------------------------------------------------------ #
    # Rider management
    # ------------------------------------------------------------------ #
    def can_recruit(self):
        """Return True if funds meet the recruitment threshold."""
        return self.funds >= self.config["recruit_threshold"]

    def idle_riders(self):
        """Return riders that have no active orders."""
        return [r for r in self.riders if not r.has_active_order()]

    def recruit_rider(self):
        """Hire a new rider, deducting the recruitment cost from funds.

        Returns:
            Rider: The newly created rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        logger.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider from the pool.

        Returns:
            bool: True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.has_active_order() or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    # ------------------------------------------------------------------ #
    # Orders and simulation
    # ------------------------------------------------------------------ #
    def create_order(self, res_pos, cus_pos):
        """Create a new pending order through the order manager."""
        return self.order_manager.create_order(res_pos, cus_pos)

    def dispatch(self):
        """Assign pending orders; returns list of (order, rider) pairs."""
        return self.order_manager.dispatch_pending(self)

    def has_unfinished_orders(self):
        """Return True if any order is not yet completed."""
        return any(o.status != "completed" for o in self.order_manager.orders)

    def advance(self, ticks=1):
        """Advance the simulation by ``ticks`` units of time.

        Each tick increments the clock and moves every rider. Exceptions raised
        by a single rider are logged and that rider is recovered, so the rest of
        the system keeps running.

        Args:
            ticks (int): Number of ticks to simulate.

        Returns:
            list[tuple[int, dict]]: ``(rider_id, log_entry)`` for each event.
        """
        events = []
        for _ in range(max(0, int(ticks))):
            self.current_tick += 1
            globalvar.set_value("current_tick", self.current_tick)
            for rider in list(self.riders):
                before = len(rider.log)
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recovery path
                    logger.exception("Error while moving rider %s", rider.rider_id)
                    rider.recover()
                for entry in rider.log[before:]:
                    events.append((rider.rider_id, entry))
        return events

    def check_consistency(self):
        """Return a list of detected inconsistencies (empty when healthy)."""
        problems = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider identifiers")
        if ids and self.rider_id_counter < max(ids):
            problems.append("rider id counter behind existing riders")
        for order in self.order_manager.orders:
            if order.is_active and order.rider_id not in ids:
                problems.append(f"order #{order.id} references missing rider")
        return problems

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def to_dict(self):
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "config": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }

    def save_state(self, path):
        """Write the system state to ``path`` as JSON.

        Args:
            path (str): Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system(config_path=None):
    """Initialise global variables and create the system manager.

    Args:
        config_path (str | None): Optional JSON file with parameter overrides.
            Missing or invalid files fall back to the defaults.

    Returns:
        SystemManager: The initialised system.
    """
    globalvar._init()
    config = {}
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                config = loaded
        except (OSError, ValueError) as exc:
            logger.warning("Could not read config %s: %s", config_path, exc)
    system = SystemManager(config)
    logger.info("System initialised; funds=%s map=%s", system.funds, MAP_SIZE)
    return system
