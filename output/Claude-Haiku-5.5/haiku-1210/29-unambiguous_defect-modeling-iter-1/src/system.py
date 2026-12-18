"""System-level state management, simulation clock and persistence."""

import json
import logging
import os
import random

import constants as C
import globalvar
from grid import Grid
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG = {
    "initial_funds": C.INITIAL_FUNDS,
    "rider_recruitment_cost": C.RIDER_RECRUITMENT_COST,
    "delivery_reward": C.DELIVERY_REWARD,
    "random_seed": None,
}


def _gv_property(key, default=None):
    """Create a property that reads and writes a global variable."""

    def getter(self):
        """Return the global value."""
        return globalvar.get_value(key, default)

    def setter(self, value):
        """Store a new global value."""
        globalvar.set_value(key, value)

    return property(getter, setter, doc=f"Global variable '{key}'.")


class SystemManager:
    """Core facade for funds, riders, the simulation clock and state checks."""

    funds = _gv_property("funds", 0)
    rider_recruitment_cost = _gv_property(
        "rider_recruitment_cost", C.RIDER_RECRUITMENT_COST)
    rider_id_counter = _gv_property("rider_id_counter", 0)
    is_running = _gv_property("is_running", True)
    simulated_time = _gv_property("simulated_time", 0)

    @property
    def riders(self):
        """List of all riders."""
        return globalvar.get_value("riders", [])

    @property
    def orders(self):
        """List of all orders (history)."""
        return globalvar.get_value("orders", [])

    @property
    def grid(self):
        """The map grid."""
        return globalvar.get_value("grid")

    @property
    def path_planner(self):
        """The path planner."""
        return globalvar.get_value("path_planner")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        self.funds = int(self.funds) + int(amount)

    def stop(self):
        """Request termination of the main loop."""
        self.is_running = False

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Exceptions raised by an individual rider are logged and do not stop
        the simulation for other riders.
        """
        self.simulated_time = int(self.simulated_time) + 1
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("rider %s failed during tick", rider.rider_id)
        self.check_consistency()

    def check_consistency(self):
        """Verify and automatically repair the system state.

        Returns:
            List of human-readable issues found (and repaired).
        """
        issues = []
        grid = self.grid
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)

            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before:
                issues.append(f"rider {rider.rider_id} held completed orders")

            if rider.state == C.STATE_IDLE and rider.orders:
                rider.state = C.STATE_PICKING_UP
                issues.append(f"rider {rider.rider_id} idle with orders")
            if rider.state != C.STATE_IDLE and not rider.orders:
                rider.state = C.STATE_IDLE
                rider.route = []
                issues.append(f"rider {rider.rider_id} active without orders")

            if not grid.in_bounds(rider.x, rider.y):
                rider.x = min(max(rider.x, 0), grid.map_size)
                rider.y = min(max(rider.y, 0), grid.map_size)
                issues.append(f"rider {rider.rider_id} clamped into map")
            elif not grid.is_road(rider.x, rider.y):
                rider.x, rider.y = grid.snap_to_node(rider.x, rider.y)
                rider.route = []
                issues.append(f"rider {rider.rider_id} moved back onto road")

        for issue in issues:
            logger.warning("consistency: %s", issue)
        return issues

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the system state."""
        return {
            "parameters": {
                "rider_recruitment_cost": self.rider_recruitment_cost,
                "map_size": C.MAP_SIZE,
                "cell_size": C.CELL_SIZE,
            },
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "simulated_time": self.simulated_time,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_state(self, path):
        """Persist the system state to a JSON file atomically.

        Args:
            path: Destination file path.
        """
        data = self.to_dict()
        temp_path = f"{path}.tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(temp_path, path)
        logger.info("state saved to %s", path)


def load_config(path):
    """Load system parameters from a JSON configuration file.

    Args:
        path: Path to the JSON file.

    Returns:
        Dictionary with the recognised keys, or an empty dictionary if the
        file is missing or invalid.
    """
    if not path:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.warning("config file %s not found; using defaults", path)
        return {}
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("cannot read config %s: %s", path, exc)
        return {}
    if not isinstance(data, dict):
        logger.error("config %s must contain a JSON object", path)
        return {}
    return {key: data[key] for key in DEFAULT_CONFIG if key in data}


def init_system(config_path=None):
    """Initialise all global state and return the system manager.

    Sets up funds, an empty rider list, the rider id counter (0), the running
    flag (True), the simulated clock (0) and the 8x8 grid with its planner.

    Args:
        config_path: Optional JSON configuration file overriding defaults.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    config = dict(DEFAULT_CONFIG)
    config.update(load_config(config_path))

    if config.get("random_seed") is not None:
        random.seed(config["random_seed"])

    grid = Grid()
    planner = PathPlanner(grid)
    globalvar.set_value("grid", grid)
    globalvar.set_value("path_planner", planner)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("rider_recruitment_cost",
                        int(config["rider_recruitment_cost"]))
    globalvar.set_value("delivery_reward", int(config["delivery_reward"]))
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("simulated_time", 0)
    globalvar.set_value("riders", [])
    globalvar.set_value("orders", [])
    globalvar.set_value("config", config)
    logger.info("system initialised with config %s", config)
    return SystemManager()
