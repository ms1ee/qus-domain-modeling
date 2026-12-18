"""System state, rider recruitment, the simulation tick and persistence."""

import json
import logging
import os

import globalvar
from constants import MAP_SIZE
from order import OrderManager
from rider import Rider, STATE_IDLE

LOGGER = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "initial_funds": 1000,
    "recruit_cost": 500,
    "recruit_min_funds": 300,
}


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Only keys present in DEFAULT_CONFIG are accepted. A missing or invalid
    file yields an empty dict, so defaults are used.

    Args:
        path: Path to the JSON configuration file, or None.

    Returns:
        A dict of overrides for DEFAULT_CONFIG.
    """
    if not path:
        return {}
    if not os.path.exists(path):
        LOGGER.warning("Config file %s not found; using defaults", path)
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        LOGGER.error("Could not read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        LOGGER.error("Config %s must contain a JSON object", path)
        return {}
    return {k: v for k, v in data.items() if k in DEFAULT_CONFIG}


class SystemManager:
    """Owns funds, riders, orders and the simulated clock.

    Attributes:
        funds: Current system funds (may become negative).
        riders: List of Rider objects.
        rider_id_counter: Last issued rider id.
        is_running: Whether the main loop should continue.
        current_tick: Current simulated time.
        order_manager: OrderManager holding all orders.
        config: Effective configuration values.
    """

    def __init__(self, config=None):
        """Create the system and register its globals.

        Args:
            config: Optional overrides for DEFAULT_CONFIG.
        """
        self.config = {**DEFAULT_CONFIG, **(config or {})}
        self.funds = int(self.config["initial_funds"])
        self.riders = []
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.order_manager = OrderManager()
        globalvar.set_value("riders", self.riders)
        globalvar.set_value("current_tick", 0)
        globalvar.set_value("system", self)

    # ------------------------------------------------------------------
    # Riders and recruitment
    # ------------------------------------------------------------------
    def idle_rider_count(self):
        """Return the number of riders that are idle with no active orders."""
        return sum(
            1 for r in self.riders
            if r.state == STATE_IDLE and not r.has_active_orders()
        )

    def pending_order_count(self):
        """Return the number of orders waiting for assignment."""
        return len(self.order_manager.pending_orders())

    def create_rider(self):
        """Create a new rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= int(self.config["recruit_cost"])
        LOGGER.info("Recruited rider %s; funds now %s", rider.rider_id, self.funds)
        return rider

    def maybe_recruit(self):
        """Recruit a rider if funds allow and pending orders exceed idle riders.

        Returns:
            The new Rider if one was created, otherwise None.
        """
        pending = self.pending_order_count()
        if self.funds >= int(self.config["recruit_min_funds"]) and pending > self.idle_rider_count():
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Simulation control
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time and move every rider."""
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in self.riders:
            rider.move()

    def shutdown(self):
        """Stop the main loop."""
        self.is_running = False

    def completed_order_count(self):
        """Return the number of delivered orders."""
        return len(self.order_manager.completed_orders())

    def check_consistency(self):
        """Check internal invariants and return a list of problems.

        Returns:
            List of human-readable issue strings. Empty if consistent.
        """
        issues = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider ids detected")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                issues.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
            if not (0 <= rider.x <= MAP_SIZE and 0 <= rider.y <= MAP_SIZE):
                issues.append(f"rider #{rider.rider_id} is outside the map")
            in_progress = [o for o in rider.orders if o.status in
                           ("picking_up", "delivering")]
            if rider.state == STATE_IDLE and in_progress:
                issues.append(f"rider #{rider.rider_id} is idle but has orders in progress")
            if rider.state != STATE_IDLE and not rider.has_active_orders():
                issues.append(f"rider #{rider.rider_id} is busy without active orders")
        return issues

    def save_state(self, path):
        """Write system parameters, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "current_tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("State saved to %s", path)


def init_system(config_path=None):
    """Reset global state and create a fully initialised SystemManager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialised SystemManager.
    """
    globalvar._init()
    config = load_config(config_path)
    return SystemManager(config)
