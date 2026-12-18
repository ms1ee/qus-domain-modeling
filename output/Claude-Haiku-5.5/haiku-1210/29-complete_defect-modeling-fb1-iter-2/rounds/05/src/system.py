"""System state management: funds, rider recruitment and simulation ticks."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from config import CONFIG, save_state
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner
from rider import Rider

LOGGER = logging.getLogger("dispatch.system")

Point = Tuple[int, int]


@dataclass
class OrderSubmission:
    """Result of submitting an order.

    Attributes:
        order: The created order.
        rider: The rider assigned to the order, or None if queued.
        new_riders: Riders recruited during submission.
        route: Planned polyline from the rider's position through the
            restaurant to the customer (empty if queued).
    """

    order: Order
    rider: Optional[Rider]
    new_riders: List[Rider] = field(default_factory=list)
    route: List[Point] = field(default_factory=list)

    @property
    def new_rider_added(self) -> bool:
        """True if at least one rider was recruited."""
        return bool(self.new_riders)


def init_system() -> "SystemManager":
    """Initialise global state and return the system manager.

    Sets funds (from configuration, default 0), an empty rider list, the
    rider id counter (0), the running flag and simulated time (0). Riders are
    recruited when funds reach the threshold during order submission or ticks.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    globalvar.set_value("funds", int(CONFIG["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("is_running", True)
    globalvar.set_value("simulated_time", 0)
    return SystemManager()


class SystemManager:
    """Core manager for funds, riders, orders and simulation time.

    Attributes:
        planner: Path planner shared by the system.
        order_manager: Owns all orders.
    """

    def __init__(self) -> None:
        """Create the manager; state lives in the global store."""
        self.planner = PathPlanner()
        self.order_manager = OrderManager()

    # ----- global state accessors -------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    def add_funds(self, amount: int) -> int:
        """Add ``amount`` to the funds and return the new balance."""
        self.funds = self.funds + int(amount)
        return self.funds

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list stored in the global store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def simulated_time(self) -> int:
        """Current simulation tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("is_running", True))

    @is_running.setter
    def is_running(self, value: bool) -> None:
        globalvar.set_value("is_running", bool(value))

    # ----- rider management -------------------------------------------
    def create_rider(self) -> Rider:
        """Create a rider with the next id and add it to the rider list."""
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        LOGGER.info("recruited rider %d", counter)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider that has no orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if a rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.orders:
                    return False
                self.riders.remove(rider)
                return True
        return False

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds are at or above the threshold.

        Each recruited rider costs ``rider_cost`` from the funds.

        Returns:
            Riders created by this call.
        """
        threshold = int(CONFIG["recruit_threshold"])
        cost = max(1, int(CONFIG["rider_cost"]))
        created: List[Rider] = []
        while self.funds >= threshold:
            created.append(self.create_rider())
            self.funds = self.funds - cost
        return created

    # ----- orders -------------------------------------------------------
    def submit_order(
        self, restaurant: Sequence[int], customer: Sequence[int]
    ) -> OrderSubmission:
        """Create an order, recruit if needed and assign it.

        If funds have not yet reached the recruitment threshold and no rider
        exists at all, one bootstrap rider is recruited so that the system
        can serve the order and earn funds.

        Args:
            restaurant: [restaurant_x, restaurant_y] in 0-800.
            customer: [customer_x, customer_y] in 0-800.

        Returns:
            OrderSubmission describing the outcome.
        """
        order = self.order_manager.create_order(restaurant, customer)
        new_riders = self.check_recruitment()
        if not self.riders:
            new_riders.append(self.create_rider())
        rider = self.order_manager.assign(order)
        route: List[Point] = []
        if rider is not None:
            route = self.planner.plan_full_route(
                rider.position, order.res_pos, order.cus_pos
            )
        return OrderSubmission(order, rider, new_riders, route)

    # ----- simulation -----------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Increments the clock, moves every rider (recovering from errors),
        recruits riders if funds allow, and assigns pending orders.
        """
        self.simulated_time = self.simulated_time + 1
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                LOGGER.error(
                    "rider %d failed during tick; resetting", rider.rider_id,
                    exc_info=True,
                )
                rider.reset_after_error()
        self.check_recruitment()
        self.order_manager.assign_pending()

    def run_until_order_done(
        self, order: Order, max_ticks: Optional[int] = None
    ) -> int:
        """Run ticks until ``order`` is completed or the limit is reached.

        Args:
            order: Order to wait for.
            max_ticks: Tick limit; defaults to configuration.

        Returns:
            Number of ticks executed.
        """
        limit = int(max_ticks or CONFIG["max_ticks_per_order"])
        ticks = 0
        while not order.is_completed and ticks < limit:
            self.tick()
            ticks += 1
        return ticks

    # ----- persistence --------------------------------------------------
    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dict."""
        return {
            "simulated_time": self.simulated_time,
            "funds": self.funds,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def shutdown(self) -> Optional[str]:
        """Stop the main loop and persist state to the configured file.

        Returns:
            The state file path if saved successfully, else None.
        """
        self.is_running = False
        path = str(CONFIG["state_file"])
        try:
            save_state(path, self.snapshot())
            LOGGER.info("state saved to %s", path)
            return path
        except OSError as exc:
            LOGGER.error("cannot save state to %s: %s", path, exc)
            return None
