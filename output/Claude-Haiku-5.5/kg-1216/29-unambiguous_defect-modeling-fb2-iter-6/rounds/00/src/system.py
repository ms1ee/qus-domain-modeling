"""System-level state management: funds, riders, dispatching and ticks."""

import json
import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
import globalvar
from order import OrderManager, find_best_rider_for_order
from order_model import STATUS_REJECTED, Order
from path_planner import PathPlanner
from rider import Rider

logger = logging.getLogger(__name__)


class OrderSubmissionError(Exception):
    """Raised when an order cannot be dispatched."""


def init_system():
    """Initialise global state and return a ready SystemManager.

    Resets the global store, loads configuration (falling back to defaults),
    sets the initial funds, and creates an empty rider list with counter 0,
    running state True, and tick 0.

    Returns:
        A configured SystemManager instance.
    """
    globalvar._init()
    settings = config.load_settings()
    globalvar.set_value("funds", settings["initial_funds"])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("riders", [])
    globalvar.set_value("current_tick", 0)
    logger.info("System initialised with funds=%s", settings["initial_funds"])
    return SystemManager(settings)


class SystemManager:
    """Coordinates riders, orders, funds and the simulation clock.

    Funds, rider list, counters and tick are stored in ``globalvar`` so there
    is a single source of truth.
    """

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        """Create a manager.

        Args:
            settings: System parameters. Loaded from the configuration file
                when omitted.
        """
        self.settings: Dict[str, Any] = dict(settings) if settings else config.load_settings()
        self.order_manager = OrderManager()
        self.planner = PathPlanner()

    # ------------------------------------------------------------------
    # Global state accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider identifier."""
        return int(globalvar.get_value("rider_id_counter", 0) or 0)

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def is_running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @current_tick.setter
    def current_tick(self, value: int) -> None:
        globalvar.set_value("current_tick", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def idle_riders(self) -> List[Rider]:
        """Return riders that are currently idle."""
        return [r for r in self.riders if r.is_idle()]

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self) -> bool:
        """Return True when funds and the rider cap allow a new recruit."""
        return (len(self.riders) < int(self.settings["max_riders"])
                and self.funds >= int(self.settings["recruit_cost"]))

    def recruit_rider(self) -> Rider:
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            The newly created Rider.

        Raises:
            OrderSubmissionError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise OrderSubmissionError("Cannot recruit a rider: limit reached or insufficient funds.")
        self.funds = self.funds - int(self.settings["recruit_cost"])
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    # ------------------------------------------------------------------
    # Dispatching
    # ------------------------------------------------------------------
    def build_route(self, rider: Rider, order: Order) -> Tuple[List[Tuple[int, int]], int, int]:
        """Compute the estimated route: rider -> restaurant -> customer.

        Returns:
            Tuple of (route points including the start, total distance, ETA in ticks).
        """
        start = rider.position
        route = [start] + self.planner.plan_sequence(start, [order.restaurant, order.customer])
        distance = PathPlanner.path_length(route)
        eta = math.ceil(distance / rider.speed) if rider.speed > 0 else 0
        return route, distance, eta

    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order, recruit a rider if needed, and assign the order.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]``.
            cus_pos: ``[customer_x, customer_y]``.

        Returns:
            A dict with keys: order, rider, new_rider, restaurant, customer,
            route, distance, eta_ticks.

        Raises:
            OrderSubmissionError: If no rider can serve the order.
            ValueError: If coordinates are invalid.
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        new_rider = False
        try:
            if not self.idle_riders() and self.can_recruit():
                self.recruit_rider()
                new_rider = True
            rider = find_best_rider_for_order(order)
            if rider is None:
                raise OrderSubmissionError(
                    "No riders available and insufficient funds to recruit one.")
        except OrderSubmissionError:
            order.set_status(STATUS_REJECTED)
            self.order_manager.remove_order(order)
            raise

        self.order_manager.assign(order, rider)
        route, distance, eta = self.build_route(rider, order)
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "route": route,
            "distance": distance,
            "eta_ticks": eta,
        }

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> Dict[str, Any]:
        """Advance the simulation by one tick.

        Every rider moves once, completed orders are settled (delivery fee
        credited) and operating costs are charged.

        Returns:
            A dict with keys "tick" (new tick value) and "completed" (orders
            delivered during this tick).
        """
        self.current_tick = self.current_tick + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider %d failed to move; state reset to idle", rider.rider_id)
                rider.state = 0
                rider.path = []
        completed = self.order_manager.settle_completed()
        self.funds = self.funds + int(self.settings["delivery_fee"]) * len(completed)
        self.funds = self.funds - int(self.settings["operating_cost_per_tick"]) * len(self.riders)
        if self.funds < 0:
            logger.warning("System funds are negative: %d", self.funds)
        return {"tick": self.current_tick, "completed": completed}

    def stop(self) -> None:
        """Signal the main loop to exit."""
        self.is_running = False

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path: str) -> None:
        """Write settings, funds, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        payload = {
            "settings": self.settings,
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        logger.info("State saved to %s", path)
