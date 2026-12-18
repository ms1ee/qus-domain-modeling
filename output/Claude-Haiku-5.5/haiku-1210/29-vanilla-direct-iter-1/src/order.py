"""Order assignment and lifecycle management.

Assignment strategy: the rider with the lowest effective cost is chosen,
where cost = Euclidean distance to the restaurant plus a load penalty per
order already held. This keeps the closest rider as the primary criterion
while spreading work across riders (load balancing).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

import globalvar
from order_model import Order
from path_planner import euclidean
from rider import Rider

if TYPE_CHECKING:  # pragma: no cover
    from system import SystemManager

logger = logging.getLogger("dispatch.order")

DEFAULT_MAX_ORDERS = 3
LOAD_PENALTY = 150  # distance units added per order already assigned


def _max_orders_per_rider() -> int:
    """Return the configured maximum number of concurrent orders per rider."""
    config = globalvar.get_value("config", {}) or {}
    return int(config.get("max_orders_per_rider", DEFAULT_MAX_ORDERS))


def find_best_rider_for_order(order: Order) -> Optional[Rider]:
    """Select the best rider for an order.

    Effective cost = Euclidean distance from rider to restaurant
    + LOAD_PENALTY * number_of_orders_held. Riders at capacity are skipped.

    Args:
        order: The order needing a rider.

    Returns:
        The selected Rider, or None if no rider has spare capacity.
    """
    best: Optional[Rider] = None
    best_key: Optional[Tuple[float, int]] = None
    limit = _max_orders_per_rider()
    for rider in globalvar.get_value("riders", []) or []:
        load = len(rider.orders)
        if load >= limit:
            continue
        distance = euclidean(rider.position, order.res_pos)
        key = (distance + LOAD_PENALTY * load, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates, assigns and tracks orders for the dispatch system."""

    def __init__(self, system: "SystemManager") -> None:
        """Bind the manager to a SystemManager used for recruitment.

        Args:
            system: The system manager controlling funds and riders.
        """
        self.system = system

    @property
    def orders(self) -> List[Order]:
        """All orders created in this session."""
        return globalvar.get_value("orders", [])

    @property
    def pending(self) -> List[Order]:
        """Orders still waiting for a rider."""
        return globalvar.get_value("pending_orders", [])

    def create_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> Order:
        """Create an order and place it in the pending queue.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            The newly created Order.
        """
        order = Order(res_pos, cus_pos)
        self.orders.append(order)
        self.pending.append(order)
        logger.info("Order %s created", order.id)
        return order

    def assign_order(self, order: Order) -> Optional[Rider]:
        """Assign one pending order to the best available rider.

        Args:
            order: Pending order to assign.

        Returns:
            The rider that accepted the order, or None if none is available.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None
        order.assign_to(rider.rider_id)
        rider.accept_order(order)
        if any(item is order for item in self.pending):
            self.pending[:] = [item for item in self.pending if item is not order]
        logger.info("Order %s assigned to rider %s", order.id, rider.rider_id)
        return rider

    def _assign_all(self) -> List[Tuple[Order, Rider]]:
        """Try to assign every pending order, in FIFO order."""
        assignments: List[Tuple[Order, Rider]] = []
        for order in list(self.pending):
            rider = self.assign_order(order)
            if rider is not None:
                assignments.append((order, rider))
        return assignments

    def process_pending(self) -> Tuple[List[Tuple[Order, Rider]], List[Rider]]:
        """Assign pending orders, recruiting riders when needed.

        Flow: assign to existing riders -> if orders remain and pending
        exceeds idle riders, recruit (funds permitting) -> assign again.

        Returns:
            Tuple of (assignments made, riders newly recruited).
        """
        assignments = self._assign_all()
        new_riders: List[Rider] = []
        if self.pending:
            new_riders = self.system.recruit_if_needed(len(self.pending))
            if new_riders:
                assignments.extend(self._assign_all())
        return assignments, new_riders

    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]) -> dict:
        """Create an order and run assignment, returning a result summary.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Dictionary with keys:
                "order": the Order,
                "rider": Rider assigned to this order or None,
                "new_rider": True if any rider was recruited,
                "new_riders": list of recruited riders.
        """
        order = self.create_order(res_pos, cus_pos)
        assignments, new_riders = self.process_pending()
        assigned_rider = None
        for assigned_order, rider in assignments:
            if assigned_order is order:
                assigned_rider = rider
                break
        return {
            "order": order,
            "rider": assigned_rider,
            "new_rider": bool(new_riders),
            "new_riders": new_riders,
        }
