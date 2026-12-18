"""System initialisation, funds, rider recruitment and simulation clock."""

import json
import logging
import os

import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger("dispatch.system")

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
STATE_PATH = "dispatch_state.json"
GRID_CELLS = 8
CELL_SIZE = 100

DEFAULT_CONFIG = {
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "order_fee": 100,
    "rider_wage": 20,
    "rider_speed": 50,
    "load_penalty": 150,
    "max_wait_ticks": 2,
    "drain_limit": 5000,
}


def load_config(path=None):
    """Load system parameters from a JSON file, falling back to defaults.

    Args:
        path: Optional path to a JSON configuration file.

    Returns:
        Dictionary of configuration parameters.
    """
    config = dict(DEFAULT_CONFIG)
    path = path or CONFIG_PATH
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        logger.info("No config file at %s; using defaults", path)
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read config %s (%s); using defaults", path, exc)
        return config
    if isinstance(data, dict):
        config.update(data)
    else:
        logger.warning("Config file %s does not contain an object; ignored", path)
    return config


def init_system(config_path=None):
    """Initialise global variables and load configuration.

    Sets riders to an empty list, the rider ID counter to 0, the running
    flag to True, the grid map and the simulated time to 0.

    Args:
        config_path: Optional path to a JSON configuration file.
    """
    globalvar._init()
    globalvar.set_value("config", load_config(config_path))
    logger.info("System initialised")


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self, config_path=None):
        """Initialise the system and its order manager.

        Args:
            config_path: Optional path to a JSON configuration file.
        """
        init_system(config_path)
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def riders(self):
        """Return the list of riders."""
        return globalvar.get_value("riders")

    @property
    def funds(self):
        """Return the current fund balance."""
        return globalvar.get_value("funds", 0)

    @property
    def tick_count(self):
        """Return the current simulated time."""
        return globalvar.get_value("tick", 0)

    @staticmethod
    def _cfg(key):
        """Return a configuration value with its built-in default."""
        return globalvar.get_config(key, DEFAULT_CONFIG[key])

    def is_running(self):
        """Return the value of the system running flag."""
        return bool(globalvar.get_value("running", False))

    def shutdown(self):
        """Clear the running flag so the main loop terminates."""
        globalvar.set_value("running", False)
        logger.info("System shut down")

    # ------------------------------------------------------------------ #
    # Riders and funds
    # ------------------------------------------------------------------ #
    def create_rider(self):
        """Create a new rider with a unique ID and add it to the rider list.

        Returns:
            The new Rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("New rider %d recruited", counter)
        return rider

    def recruit_if_needed(self):
        """Recruit a rider when funds reach the recruitment threshold.

        The recruitment cost is deducted from the funds.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds >= int(self._cfg("recruit_threshold")):
            globalvar.add_funds(-int(self._cfg("recruit_cost")))
            return self.create_rider()
        return None

    # ------------------------------------------------------------------ #
    # Orders
    # ------------------------------------------------------------------ #
    def submit_order(self, restaurant, customer):
        """Create an order, collect its fee, recruit if needed and assign it.

        Args:
            restaurant: [x, y] restaurant coordinates (0-800).
            customer: [x, y] customer coordinates (0-800).

        Returns:
            Dictionary with keys "order", "restaurant" (grid point),
            "customer" (grid point), "new_rider" (Rider or None) and
            "rider" (assigned Rider or None when pending).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        order = self.order_manager.create_order(restaurant, customer)
        globalvar.add_funds(int(self._cfg("order_fee")))
        new_rider = self.recruit_if_needed()
        rider = self.order_manager.assign_order(order)
        return {
            "order": order,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider": rider,
        }

    def active_order_count(self):
        """Return the number of orders not yet completed."""
        return len(self.order_manager.active_orders())

    # ------------------------------------------------------------------ #
    # Simulation clock
    # ------------------------------------------------------------------ #
    def tick(self):
        """Advance the simulation by one unit of time.

        Steps: increment the clock once, recruit riders if funds allow, assign
        pending orders, move every rider (errors are isolated per rider and
        the rider state is repaired), and refresh the grid occupancy map.

        Returns:
            List of event dictionaries generated during this tick. Each has
            the keys "rider_id", "event", "order_id", "time", "x", "y", "state".
        """
        globalvar.set_value("tick", self.tick_count + 1)
        before = {r.rider_id: len(r.log) for r in self.riders}
        try:
            self.recruit_if_needed()
            self.order_manager.assign_pending()
        except Exception:  # pragma: no cover - defensive recovery
            logger.exception("Dispatch step failed; continuing")
        for rider in list(self.riders):
            try:
                rider.move(advance_clock=False)
            except Exception:
                logger.exception("Rider %d failed; repairing state", rider.rider_id)
                try:
                    rider.repair_state()
                except Exception:
                    logger.exception("Rider %d repair failed", rider.rider_id)
        events = []
        for rider in self.riders:
            for entry in rider.log[before.get(rider.rider_id, 0):]:
                events.append({"rider_id": rider.rider_id, **entry})
        self.refresh_grid()
        return events

    def refresh_grid(self):
        """Recompute rider counts for each cell of the 8x8 grid map."""
        grid = [[0] * GRID_CELLS for _ in range(GRID_CELLS)]
        for rider in self.riders:
            col = min(rider.x // CELL_SIZE, GRID_CELLS - 1)
            row = min(rider.y // CELL_SIZE, GRID_CELLS - 1)
            grid[row][col] += 1
        globalvar.set_value("grid", grid)

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def save_state(self, path=STATE_PATH):
        """Write riders, orders, funds and counters to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_counter": globalvar.get_value("order_counter", 0),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.all_orders()],
            "pending_order_ids": [o.id for o in self.order_manager.pending_orders()],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path=STATE_PATH):
        """Restore riders, orders, funds and counters from a JSON file.

        Args:
            path: Source file path.

        Raises:
            OSError / ValueError: If the file cannot be read or parsed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        orders = [Order.from_dict(d) for d in data.get("orders", [])]
        by_id = {o.id: o for o in orders}
        riders = [Rider.from_dict(d, by_id) for d in data.get("riders", [])]
        pending = [by_id[i] for i in data.get("pending_order_ids", []) if i in by_id]
        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("pending_orders", pending)
        globalvar.set_value("funds", int(data.get("funds", 0)))
        globalvar.set_value("tick", int(data.get("tick", 0)))
        globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
        globalvar.set_value("order_counter", int(data.get("order_counter", 0)))
        for rider in riders:
            rider.repair_state()
        self.refresh_grid()
        logger.info("State loaded from %s", path)
