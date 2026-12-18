"""System-level management: funds, rider recruitment, persistence.

:func:`init_system` resets the global state and creates the
:class:`SystemManager`, which owns the funds balance, the rider list and the
simulation tick loop.
"""

import json
import logging
import os

import globalvar
from grid import CELL_SIZE, MAP_SIZE
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_PENDING, ACTIVE_STATUSES
from rider import Rider, STATE_IDLE

logger = logging.getLogger(__name__)

CONFIG_PATH = "config.json"
STATE_PATH = "state.json"
DEFAULT_CONFIG = {
    "initial_funds": 300,
    "recruit_threshold": 300,
    "recruit_cost": 300,
    "rider_speed": 25,
    "order_fee": 120,
    "per_cell_cost": 10,
    "max_run_ticks": 2000,
}


def load_config(path=CONFIG_PATH):
    """Load system parameters from a JSON configuration file.

    Missing or invalid files fall back to ``DEFAULT_CONFIG``. Only known
    integer keys are accepted.

    Args:
        path: Path of the JSON configuration file.

    Returns:
        A dictionary with all configuration keys.
    """
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return config
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("could not read config %s: %s", path, exc)
        return config

    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            value = data.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                config[key] = value
    return config


def init_system(config_path=CONFIG_PATH):
    """Initialise global state and start the system manager.

    Sets the rider list, rider ID counter, funds, running flag and tick
    counter, then creates the :class:`SystemManager` (which may recruit the
    first rider) and stores it under the key ``"system_manager"``.

    Args:
        config_path: Optional path to the JSON configuration file.
    """
    globalvar._init()
    config = load_config(config_path)
    globalvar.set_value("config", config)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("funds", int(config["initial_funds"]))
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("pending_orders", [])
    globalvar.set_value("system_manager", SystemManager())
    logger.info("system initialised with %d rider(s)",
                len(globalvar.get_value("riders")))


class SystemManager:
    """Manages funds, riders, order dispatch and the simulation loop."""

    def __init__(self):
        """Create the manager and recruit riders if funds allow."""
        self.config = globalvar.get_value("config") or dict(DEFAULT_CONFIG)
        self.orders = OrderManager()
        self.recruit_if_funded()

    @staticmethod
    def get_instance():
        """Return the process-wide SystemManager created by init_system."""
        return globalvar.get_value("system_manager")

    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self):
        """Current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _add_funds(self, amount):
        """Add ``amount`` (may be negative) to the fund balance."""
        globalvar.set_value("funds", int(self.funds) + int(amount))

    def recruit_if_funded(self):
        """Recruit a rider if funds are at or above the recruit threshold.

        Returns:
            The new :class:`Rider`, or None if no recruitment happened.
        """
        if self.funds >= int(self.config["recruit_threshold"]):
            return self.add_rider()
        return None

    def add_rider(self, charge=True):
        """Create a new idle rider with an auto-incremented ID.

        Args:
            charge: If True, the recruit cost is deducted from funds.

        Returns:
            The newly created :class:`Rider`.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self.config["rider_speed"]))
        self.riders.append(rider)
        if charge:
            self._add_funds(-int(self.config["recruit_cost"]))
        logger.info("rider #%s recruited", counter)
        return rider

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id):
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            The removed :class:`Rider`.

        Raises:
            ValueError: If the rider does not exist or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None:
            raise ValueError(f"no rider with id {rider_id}")
        if rider.orders:
            raise ValueError(
                f"rider #{rider_id} still has {len(rider.orders)} order(s)")
        self.riders.remove(rider)
        return rider

    def submit_order(self, coords):
        """Create an order, recruit if needed and dispatch it.

        Args:
            coords: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A dictionary with keys ``"order"``, ``"rider"`` (may be None) and
            ``"new_rider"`` (True if a rider was recruited for this call).
        """
        new_rider = self.recruit_if_funded()
        order = self.orders.create_order(coords)
        rider = self.orders.dispatch(order)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider is not None,
        }

    def run_until_order_complete(self, order, max_ticks=None):
        """Advance the simulation until ``order`` is completed.

        Args:
            order: The order to wait for.
            max_ticks: Upper bound on ticks; defaults to the configuration.

        Returns:
            The number of ticks that were simulated.
        """
        limit = (int(max_ticks) if max_ticks is not None
                 else int(self.config["max_run_ticks"]))
        elapsed = 0
        while order.status != STATUS_COMPLETED and elapsed < limit:
            self.tick()
            elapsed += 1
        return elapsed

    def tick(self):
        """Advance the whole system by one unit of simulated time.

        Every rider moves, completed orders are settled (fees minus travel
        cost are credited to funds), new riders are recruited if funds allow,
        and pending orders are dispatched.

        Returns:
            List of orders completed during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        completed = []
        for rider in list(self.riders):
            completed.extend(rider.move())
        for order in completed:
            self._settle(order)
        self.recruit_if_funded()
        self.orders.dispatch_pending()
        return completed

    def _settle(self, order):
        """Credit income for a completed order to the fund balance.

        Income = order fee minus a per-cell travel cost for the delivery
        distance. Income can be negative for long deliveries.

        Args:
            order: The completed order.
        """
        cells = order.distance // CELL_SIZE
        income = (int(self.config["order_fee"])
                  - cells * int(self.config["per_cell_cost"]))
        order.income = income
        self._add_funds(income)

    def check_consistency(self):
        """Verify and repair global state after an unexpected error.

        Returns:
            A list of human-readable descriptions of problems fixed.
        """
        problems = []
        funds = globalvar.get_value("funds")
        if not isinstance(funds, int) or isinstance(funds, bool):
            globalvar.set_value("funds", 0)
            problems.append("funds value was invalid and reset to 0")

        seen = set()
        max_id = 0
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            max_id = max(max_id, rider.rider_id)
            if not rider.orders and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.route = []
                rider.special_case = False
                problems.append(f"rider #{rider.rider_id} state reset to idle")
            rider.x = min(max(rider.x, 0), MAP_SIZE)
            rider.y = min(max(rider.y, 0), MAP_SIZE)

        counter = globalvar.get_value("rider_id_counter", 0)
        if counter < max_id:
            globalvar.set_value("rider_id_counter", max_id)
            problems.append("rider ID counter was behind and was corrected")

        pending = globalvar.get_value("pending_orders", [])
        valid_pending = [order for order in pending
                         if order.status == STATUS_PENDING]
        if len(valid_pending) != len(pending):
            pending[:] = valid_pending
            problems.append("stale entries removed from the pending queue")
        return problems

    def save_state(self, path=STATE_PATH):
        """Write system parameters, riders and order history to JSON.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "config": self.config,
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": rider.rider_id,
                    "x": rider.x,
                    "y": rider.y,
                    "speed": rider.speed,
                    "state": rider.state,
                    "special_case": rider.special_case,
                    "order_ids": [order.id for order in rider.orders],
                    "log": rider.log,
                }
                for rider in self.riders
            ],
            "orders": [order.to_dict()
                       for order in self.orders.all_orders()],
        }
        temp_path = path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, default=str)
        os.replace(temp_path, path)
        logger.info("state saved to %s", path)
        return path

    def active_orders(self):
        """Return all orders that are currently being handled by riders."""
        return [order for order in self.orders.all_orders()
                if order.status in ACTIVE_STATUSES]
