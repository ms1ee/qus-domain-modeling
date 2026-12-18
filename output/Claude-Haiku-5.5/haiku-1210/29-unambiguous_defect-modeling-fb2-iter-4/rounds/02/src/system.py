"""System manager: funds, rider recruitment, order submission, ticks and persistence."""

import json
import logging

import globalvar
from config import DEFAULT_SETTINGS, MAX_ORDERS_PER_RIDER, RIDER_STATE_IDLE
from order import OrderManager
from order_model import Order, sync_order_ids
from path_planner import PathPlanner
from rider import Rider

LOGGER = logging.getLogger(__name__)


class SystemManager:
    """Central coordinator for funds, riders, orders and simulation time.

    Attributes:
        funds: Integer system balance (may be negative).
        rider_id_counter: Last issued rider ID.
        is_running: Main-loop control flag.
        current_tick: Simulated time.
        recruitment_cost: Cost deducted per recruited rider.
        max_riders: Upper bound on the fleet size.
        delivery_fee: Revenue credited per completed delivery.
        order_manager: Order lifecycle manager.
        path_planner: Shared route planner.
    """

    def __init__(self, settings=None):
        """Create the system with the given (or default) settings.

        Args:
            settings: Optional dictionary overriding ``DEFAULT_SETTINGS``.
        """
        cfg = dict(DEFAULT_SETTINGS)
        cfg.update(settings or {})
        self.settings = cfg
        self.funds = int(cfg["initial_funds"])
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = int(cfg["recruitment_cost"])
        self.max_riders = int(cfg["max_riders"])
        self.delivery_fee = int(cfg["delivery_fee"])
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()
        globalvar.set_value("riders", [])
        globalvar.set_value("current_tick", 0)

    @property
    def riders(self):
        """Return the rider roster (``list[Rider]``) from the global store."""
        return globalvar.get_value("riders")

    def idle_riders(self):
        """Return riders that are idle and have no assigned orders.

        Returns:
            list[Rider]: Free riders.
        """
        return [r for r in self.riders
                if r.state == RIDER_STATE_IDLE and not r.orders]

    def can_recruit(self):
        """Return True when funds and fleet size permit recruiting a rider."""
        return self.funds >= self.recruitment_cost and len(self.riders) < self.max_riders

    def recruit_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider: The new rider, or None when recruitment is not possible.
        """
        if not self.can_recruit():
            return None
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.funds -= self.recruitment_cost
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s (funds now %s)", rider.rider_id, self.funds)
        return rider

    def submit_order(self, restaurant_pos, customer_pos):
        """Create an order, recruiting a rider if none is idle, and assign it.

        Args:
            restaurant_pos: Restaurant input coordinates ``(x, y)``.
            customer_pos: Customer input coordinates ``(x, y)``.

        Returns:
            dict: Keys ``order``, ``rider``, ``new_rider`` and ``error``
            (None on success).
        """
        try:
            order = self.order_manager.create_order(restaurant_pos, customer_pos)
        except ValueError as exc:
            return {"order": None, "rider": None, "new_rider": False, "error": str(exc)}

        new_rider = False
        if not self.idle_riders() and self.can_recruit():
            if self.recruit_rider() is not None:
                new_rider = True

        rider = self.order_manager.assign_order(order)
        if rider is None:
            return {"order": order, "rider": None, "new_rider": new_rider,
                    "error": f"No rider has spare capacity (max {MAX_ORDERS_PER_RIDER} "
                             f"orders each) and recruitment is unavailable."}
        return {"order": order, "rider": rider, "new_rider": new_rider, "error": None}

    def tick(self):
        """Advance simulated time by one unit and move every rider.

        Per-rider exceptions are logged and the rider is recovered so one
        failure does not stop the simulation.

        Returns:
            list[Order]: Orders completed during this tick.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        completed_total = []
        for rider in list(self.riders):
            try:
                completed = rider.move()
            except Exception:  # pylint: disable=broad-except
                LOGGER.exception("Rider %s failed at tick %s; recovering.",
                                 rider.rider_id, self.current_tick)
                rider.reset_after_error()
                continue
            for order in completed:
                self.funds += self.delivery_fee
                completed_total.append(order)
        return completed_total

    def check_consistency(self):
        """Verify internal invariants and report any problems.

        Returns:
            list[str]: Human-readable problem descriptions (empty when healthy).
        """
        problems = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("Duplicate rider IDs detected.")
        if ids and self.rider_id_counter < max(ids):
            problems.append("Rider ID counter is behind the largest rider ID.")
        for rider in self.riders:
            if rider.state not in (0, 1, 2):
                problems.append(f"Rider {rider.rider_id} has invalid state {rider.state}.")
            if len(rider.orders) > MAX_ORDERS_PER_RIDER:
                problems.append(f"Rider {rider.rider_id} exceeds the order capacity.")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"Order {order.id} is held by rider {rider.rider_id} "
                        f"but assigned to {order.rider_id}.")
        return problems

    def save_state(self, path):
        """Persist settings, funds, riders and order history as JSON.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "settings": self.settings,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "recruitment_cost": self.recruitment_cost,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("State saved to %s", path)

    def load_state(self, path):
        """Restore system state from a JSON file written by :meth:`save_state`.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid state file: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("State file must contain a JSON object.")
        try:
            funds = int(data["funds"])
            counter = int(data["rider_id_counter"])
            tick = int(data["current_tick"])
            cost = int(data.get("recruitment_cost", self.recruitment_cost))
            orders = [Order.from_dict(item) for item in data.get("orders", [])]
            by_id = {order.id: order for order in orders}
            riders = []
            for item in data.get("riders", []):
                rider = Rider.from_dict(item)
                rider.orders = [by_id.get(o.id, o) for o in rider.orders]
                riders.append(rider)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"Corrupt state data: {exc}") from exc

        self.funds = funds
        self.rider_id_counter = counter
        self.current_tick = tick
        self.recruitment_cost = cost
        self.order_manager.orders = orders
        sync_order_ids(max((o.id for o in orders), default=0))
        globalvar.set_value("riders", riders)
        globalvar.set_value("current_tick", tick)
        LOGGER.info("State loaded from %s", path)


def init_system(settings=None):
    """Initialise global variables and create the system manager.

    Args:
        settings: Optional settings dictionary (see ``config.load_config``).

    Returns:
        SystemManager: The initialised system.
    """
    globalvar._init()  # pylint: disable=protected-access
    return SystemManager(settings)
