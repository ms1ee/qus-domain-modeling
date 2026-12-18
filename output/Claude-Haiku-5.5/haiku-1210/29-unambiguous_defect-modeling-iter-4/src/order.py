"""Order management: creation, bookkeeping and rider assignment."""

from __future__ import annotations

import math

import globalvar
from config import CONFIG
from order_model import Order, is_valid_coordinate
from path_planner import manhattan
from rider import Rider


class OrderManager:
    """Creates and records orders.

    Attributes:
        records: All orders created during the session (history included).
    """

    def __init__(self) -> None:
        """Create an empty order manager."""
        self.records: list[Order] = []

    def create_order(
        self,
        restaurant_x: int,
        restaurant_y: int,
        customer_x: int,
        customer_y: int,
    ) -> Order:
        """Validate coordinates and create a new order.

        Args:
            restaurant_x: Restaurant x (0-800).
            restaurant_y: Restaurant y (0-800).
            customer_x: Customer x (0-800).
            customer_y: Customer y (0-800).

        Returns:
            The newly created Order.

        Raises:
            ValueError: If any coordinate is not an integer in range.
        """
        for value in (restaurant_x, restaurant_y, customer_x, customer_y):
            if not is_valid_coordinate(value):
                raise ValueError(
                    f"coordinate {value} must be an integer in "
                    f"0-{CONFIG['map_size']}"
                )
        order = Order((restaurant_x, restaurant_y), (customer_x, customer_y))
        self.records.append(order)
        return order

    def remove_order(self, order: Order) -> None:
        """Remove an order from the records (used when a request is rejected).

        Args:
            order: Order to remove.
        """
        if order in self.records:
            self.records.remove(order)

    def active_orders(self) -> list[Order]:
        """Return orders that are not yet completed.

        Returns:
            List of active orders.
        """
        return [order for order in self.records if order.status != "completed"]

    def completed_orders(self) -> list[Order]:
        """Return completed orders.

        Returns:
            List of completed orders.
        """
        return [order for order in self.records if order.status == "completed"]


def get_order_manager() -> OrderManager:
    """Return the shared OrderManager, creating it if necessary.

    Returns:
        The global OrderManager instance.
    """
    manager = globalvar.get_value("order_manager")
    if manager is None:
        manager = OrderManager()
        globalvar.set_value("order_manager", manager)
    return manager


def estimate_pickup_ticks(rider: Rider, order: Order) -> int:
    """Estimate ticks for a rider to reach the restaurant of an order.

    Args:
        rider: Candidate rider.
        order: Order to be picked up.

    Returns:
        Estimated ticks, rounded up, using Manhattan distance.
    """
    distance = manhattan(rider.position, order.res_pos)
    return math.ceil(distance / rider.speed)


def find_best_rider_for_order(order: Order) -> Rider:
    """Select the most suitable rider for an order.

    Candidates are riders with spare capacity. The score is the estimated
    pickup time plus a load penalty per assigned order, which balances load
    among competing riders. If no candidate has capacity, a new rider is
    recruited when funds allow; otherwise the least-loaded rider is used.

    Args:
        order: Order needing a rider.

    Returns:
        The chosen Rider (not yet assigned; the caller appends the order).

    Raises:
        RuntimeError: If there are no riders and none can be recruited.
    """
    riders: list[Rider] = globalvar.get_value("riders", []) or []
    max_orders = CONFIG["max_orders_per_rider"]
    candidates = [rider for rider in riders if len(rider.orders) < max_orders]
    if not candidates:
        system = globalvar.get_value("system")
        new_rider = system.recruit_rider() if system is not None else None
        if new_rider is not None:
            candidates = [new_rider]
        elif riders:
            candidates = [min(riders, key=lambda r: (len(r.orders), r.rider_id))]
        else:
            raise RuntimeError("no riders available and insufficient funds to recruit")

    def score(rider: Rider) -> tuple[int, int]:
        """Score a candidate: lower is better; ties broken by rider id."""
        load = len(rider.orders) * CONFIG["load_penalty"]
        return (estimate_pickup_ticks(rider, order) + load, rider.rider_id)

    return min(candidates, key=score)
