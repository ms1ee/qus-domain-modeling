"""System lifecycle: initialisation, rider recruitment, funds, and ticks."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order
from rider import STATE_IDLE, Rider

LOGGER = logging.getLogger("dispatch.system")


def init_system(settings: Optional[Dict[str, Any]] = None) -> "SystemManager":
    """Initialise global state and return the system manager.

    Resets the globals (empty rider list, counter 0, running True), applies
    the funds and settings, and runs the initial recruitment check.

    Args:
        settings: Optional settings dictionary overriding the defaults.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    if settings:
        globalvar.set_value("settings", dict(settings))
    globalvar.set_value("funds", int(globalvar.get_setting("initial_funds")))
    manager = SystemManager()
    manager.check_recruitment()
    LOGGER.info("System initialised with %d rider(s)", len(manager.riders))
    return manager


class SystemManager:
    """Manages funds, riders, and the simulation clock.

    Attributes:
        order_manager: OrderManager handling order creation and assignment.
    """

    def __init__(self) -> None:
        """Create the system manager and its order manager."""
        self.order_manager = OrderManager()

    # ------------------------------------------------------------------
    # State accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)

    def add_funds(self, amount: int) -> int:
        """Adjust the fund balance.

        Args:
            amount: Amount to add (negative to spend).

        Returns:
            The new balance.
        """
        new_balance = self.funds + int(amount)
        globalvar.set_value("funds", new_balance)
        return new_balance

    # ------------------------------------------------------------------
    # Rider CRUD and recruitment
    # ------------------------------------------------------------------
    def next_rider_id(self) -> int:
        """Issue the next unique rider ID."""
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        return counter

    def create_rider(self) -> Rider:
        """Create an idle rider and add it to the rider list."""
        rider = Rider(self.next_rider_id())
        self.riders.append(rider)
        LOGGER.info("Recruited rider %d", rider.rider_id)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with the given ID, or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: ID of the rider to remove.

        Returns:
            True if removed, False if the rider is missing or still has orders.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != STATE_IDLE:
            return False
        self.riders.remove(rider)
        LOGGER.info("Removed rider %d", rider_id)
        return True

    def check_recruitment(self) -> List[Rider]:
        """Recruit riders while funds meet the threshold.

        Each recruit costs ``recruit_cost`` funds. Recruitment stops at
        ``max_riders``.

        Returns:
            Riders hired by this call (possibly empty).
        """
        threshold = int(globalvar.get_setting("recruit_threshold"))
        cost = int(globalvar.get_setting("recruit_cost"))
        max_riders = int(globalvar.get_setting("max_riders"))
        hired: List[Rider] = []
        while self.funds >= threshold and len(self.riders) < max_riders:
            self.add_funds(-cost)
            hired.append(self.create_rider())
        return hired

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Moves every rider, settles completed orders (fee income minus rider
        pay), and runs the recruitment check. A failing rider is reset to a
        consistent state instead of stopping the simulation.

        Returns:
            Orders completed during this tick.
        """
        globalvar.set_value("tick", self.tick_count + 1)
        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                finished = rider.move()
            except Exception:  # noqa: BLE001 - recovery path by design
                LOGGER.exception("Rider %d failed to move; resetting route", rider.rider_id)
                self._recover_rider(rider)
                continue
            for order in finished:
                self._settle_order(order)
                completed.append(order)
        self.check_recruitment()
        return completed

    def process_order(
        self, res_x: int, res_y: int, cus_x: int, cus_y: int
    ) -> Dict[str, Any]:
        """Create an order, assign it, and simulate until it is delivered.

        Args:
            res_x: Restaurant x coordinate.
            res_y: Restaurant y coordinate.
            cus_x: Customer x coordinate.
            cus_y: Customer y coordinate.

        Returns:
            Dictionary with keys: "order", "rider" (or None), "new_riders"
            (riders recruited before assignment), "trace" (assigned rider's
            positions per tick), "ticks", "completed" and "other_completed".

        Raises:
            ValueError: If a coordinate is invalid.
        """
        new_riders = self.check_recruitment()
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y)
        rider = self.order_manager.assign_order(order)
        result: Dict[str, Any] = {
            "order": order,
            "rider": rider,
            "new_riders": new_riders,
            "trace": [],
            "ticks": 0,
            "completed": False,
            "other_completed": [],
        }
        if rider is None:
            LOGGER.warning("No rider could accept order %d", order.id)
            return result

        trace = [rider.position()]
        max_ticks = int(globalvar.get_setting("max_ticks_per_order"))
        ticks = 0
        other_completed: List[Order] = []
        while order.status != "completed" and ticks < max_ticks:
            finished = self.tick()
            ticks += 1
            trace.append(rider.position())
            other_completed.extend(o for o in finished if o is not order)
        if order.status != "completed":
            LOGGER.error("Order %d not completed after %d ticks", order.id, ticks)
        result.update(
            trace=trace,
            ticks=ticks,
            completed=order.status == "completed",
            other_completed=other_completed,
        )
        return result

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the full system state to a JSON-compatible dictionary."""
        return {
            "settings": dict(globalvar.get_value("settings", {})),
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _settle_order(self, order: Order) -> None:
        """Apply fee income and rider pay for a delivered order."""
        fee = int(globalvar.get_setting("order_fee"))
        base_pay = int(globalvar.get_setting("rider_pay_base"))
        pay = base_pay + order.distance // 10
        new_balance = self.add_funds(fee - pay)
        LOGGER.info(
            "Order %d settled: fee %d, pay %d, funds %d",
            order.id,
            fee,
            pay,
            new_balance,
        )

    @staticmethod
    def _recover_rider(rider: Rider) -> None:
        """Reset a rider to a consistent state after an unexpected error.

        Clears the route and returns to idle; the rider re-accepts its
        remaining orders on its next move.
        """
        rider.route = []
        rider.state = STATE_IDLE
        rider.special_case = False
