"""System manager: funds, rider recruitment, ticking and persistence.

``init_system`` resets the global store, loads the JSON configuration, and
returns the ``SystemManager`` that drives the simulation.
"""

import json
import logging

import globalvar
from config import CELL_SIZE, DEFAULT_CONFIG_PATH, DEFAULT_STATE_PATH, GRID_DIM, load_config
from order import OrderManager
from path_planner import cell_to_center
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Coordinates funds, riders, orders and simulated time."""

    def __init__(self, config_path=DEFAULT_CONFIG_PATH):
        """Load configuration and prepare the system state.

        Args:
            config_path: Path to the JSON configuration file.
        """
        self.config_path = config_path
        self.config = load_config(config_path)
        globalvar.set_value("config", self.config)
        globalvar.set_value("funds", int(self.config["initial_funds"]))
        self.orders = OrderManager()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self):
        """Last rider ID handed out."""
        return globalvar.get_value("rider_id_counter", 0)

    @property
    def running(self):
        """Whether the main loop should keep running."""
        return globalvar.get_value("running", True)

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self):
        """Global simulated time in ticks."""
        return globalvar.get_value("current_tick", 0)

    def add_funds(self, amount):
        """Add (or subtract when negative) funds and return the new balance."""
        self.funds = self.funds + int(amount)
        return self.funds

    # ----- rider management -------------------------------------------
    def create_rider(self):
        """Create a new idle rider with the next auto-incremented ID.

        Riders are spread across the grid cells in row-major order.

        Returns:
            The new Rider.
        """
        counter = self.rider_id_counter + 1
        globalvar.set_value("rider_id_counter", counter)
        index = counter - 1
        col = index % GRID_DIM
        row = (index // GRID_DIM) % GRID_DIM
        start = cell_to_center((col, row))
        rider = Rider(counter, speed=int(self.config["rider_speed"]), start_pos=start)
        self.riders.append(rider)
        logger.info("Recruited rider %d", counter)
        return rider

    def check_recruitment(self):
        """Recruit riders while funds are at or above the recruit threshold.

        Each recruit costs ``recruit_cost`` from the fund balance.

        Returns:
            List of newly created riders (possibly empty).
        """
        threshold = int(self.config["recruit_threshold"])
        cost = max(1, int(self.config["recruit_cost"]))
        new_riders = []
        while self.funds >= threshold:
            self.add_funds(-cost)
            new_riders.append(self.create_rider())
        return new_riders

    # ----- orders -----------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, recruit a rider if funds allow, and assign it.

        Args:
            res_pos: ``(x, y)`` restaurant location.
            cus_pos: ``(x, y)`` customer location.

        Returns:
            Dict with keys ``order`` (Order), ``new_rider`` (Rider or None) and
            ``rider`` (assigned Rider or None).
        """
        new_riders = self.check_recruitment()
        order = self.orders.create_order(res_pos, cus_pos)
        rider = self.orders.assign_order(order)
        return {
            "order": order,
            "new_rider": new_riders[-1] if new_riders else None,
            "rider": rider,
        }

    def tick(self):
        """Advance the simulation by one unit of time.

        Order: assign pending orders, move every rider, settle completed
        orders (fee income minus rider payout), then check recruitment.

        Returns:
            List of orders completed during this tick.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        self.orders.assign_pending()
        for rider in list(self.riders):
            rider.move()
        completed = self.orders.settle_completed()
        fee = int(self.config["delivery_fee"])
        payout = int(self.config["rider_payout"])
        for _ in completed:
            self.add_funds(fee)
            self.add_funds(-payout)
        self.check_recruitment()
        return completed

    def run_until_completed(self, order, max_ticks=None):
        """Tick the simulation until ``order`` is completed or a limit is hit.

        Args:
            order: The order to wait for.
            max_ticks: Safety limit; defaults to ``max_ticks_per_order``.

        Returns:
            Number of ticks executed.
        """
        limit = max_ticks or int(self.config["max_ticks_per_order"])
        ticks = 0
        while order.status != "completed" and ticks < limit:
            self.tick()
            ticks += 1
        return ticks

    # ----- consistency and persistence --------------------------------
    def check_consistency(self):
        """Detect and repair inconsistent state.

        Returns:
            List of human readable messages describing repairs made.
        """
        issues = []
        rider_ids = {rider.rider_id for rider in self.riders}

        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before:
                issues.append(f"Removed completed orders from rider #{rider.rider_id}")
            if rider.state != STATE_IDLE and not rider.orders:
                rider.reset()
                issues.append(f"Reset idle state for rider #{rider.rider_id}")

        for order in list(self.orders.active_orders):
            if order.rider_id is not None and order.rider_id not in rider_ids:
                order.rider_id = None
                order.set_status("pending")
                issues.append(f"Order #{order.id} lost its rider; re-queued")
            if order.rider_id is None and order not in self.orders.pending:
                if order.status != "completed":
                    order.set_status("pending")
                    self.orders.pending.append(order)
                    issues.append(f"Order #{order.id} re-queued as pending")

        for issue in issues:
            logger.warning(issue)
        return issues

    def save_state(self, path=DEFAULT_STATE_PATH):
        """Write parameters, funds, riders and order history to a JSON file.

        Args:
            path: Destination file.

        Returns:
            The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "parameters": self.config,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.orders.all_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path=DEFAULT_CONFIG_PATH):
    """Initialise global state and create the system manager.

    Riders start empty, the ID counter starts at 0, the running flag is True,
    and funds come from the configuration.

    Args:
        config_path: Path to the JSON configuration file.

    Returns:
        The SystemManager instance.
    """
    globalvar._init()
    manager = SystemManager(config_path)
    globalvar.set_value("system", manager)
    logger.info("System initialised with funds=%d", manager.funds)
    return manager
