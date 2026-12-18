"""Order management: creation, rider dispatch and route estimation."""

import logging
import math
from dataclasses import dataclass

import config
import globalvar
import grid
import system
from order_model import Order
from path_planner import PathPlanner
from rider import Rider, occupied_nodes

logger = logging.getLogger(__name__)


@dataclass
class DispatchResult:
    """Outcome of dispatching one order.

    Attributes:
        rider: The rider the order was assigned to.
        new_rider: True when a rider was recruited for this order.
        route: Polyline ``[start, ...corners...]`` covering pickup and delivery.
        eta_ticks: Estimated number of ticks to complete the order.
        distance: Street distance between restaurant and customer.
    """

    rider: Rider
    new_rider: bool
    route: list
    eta_ticks: int
    distance: int


def find_best_rider_for_order(order):
    """Select the best rider for an order using a distance-first strategy.

    Candidates are riders with spare order capacity. The score is the
    Manhattan distance from the rider to the restaurant plus a load penalty
    per queued order, which balances work across riders. When no candidate
    exists, a new rider is recruited if funds allow.

    Args:
        order: The order to dispatch.

    Returns:
        Rider or None: The chosen rider, or None when no rider is available
        and none can be recruited.
    """
    riders = globalvar.get_value("riders") or []
    max_orders = int(config.CONFIG["max_orders_per_rider"])
    penalty = int(config.CONFIG["load_penalty"])
    candidates = [r for r in riders if len(r.orders) < max_orders]
    if not candidates:
        recruited = system.recruit_rider()
        if recruited is None:
            logger.warning("No rider available for order #%d", order.id)
            return None
        candidates = [recruited]

    def score(rider):
        """Return the sort key for a candidate rider."""
        distance = grid.manhattan(rider.position, order.res_node)
        return (distance + penalty * len(rider.orders), rider.rider_id)

    best = min(candidates, key=score)
    logger.info("Best rider for order #%d is #%d", order.id, best.rider_id)
    return best


class OrderManager:
    """Creates orders, dispatches them to riders and estimates routes."""

    def __init__(self):
        """Create the manager with its own path planner."""
        self._planner = PathPlanner()

    @staticmethod
    def create_order(values):
        """Create an order from four coordinates.

        Args:
            values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            Order: The new, not yet dispatched order.

        Raises:
            ValueError: If the sequence length or coordinates are invalid.
        """
        if len(values) != 4:
            raise ValueError("an order needs exactly four coordinates")
        return Order((values[0], values[1]), (values[2], values[3]))

    def dispatch(self, order):
        """Assign an order to the best rider and record it in the history.

        Args:
            order: A pending order created by :meth:`create_order`.

        Returns:
            DispatchResult: Assignment details for display.

        Raises:
            RuntimeError: If no rider is available and none can be recruited.
        """
        riders_before = len(globalvar.get_value("riders") or [])
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no rider is available and funds are insufficient to recruit one")
        new_rider = len(globalvar.get_value("riders") or []) > riders_before
        route = self.build_route(rider, order)
        eta = self.estimate_ticks(rider, order)
        order.assign_to(rider.rider_id)
        history = globalvar.get_value("orders")
        if history is None:
            history = []
            globalvar.set_value("orders", history)
        history.append(order)
        return DispatchResult(rider, new_rider, route, eta, order.distance)

    def build_route(self, rider, order):
        """Build the full pickup-and-delivery polyline for a rider.

        Args:
            rider: The rider that would serve the order.
            order: The order to route.

        Returns:
            list[tuple[int, int]]: Polyline points along the street grid.
        """
        avoid = occupied_nodes(exclude=rider)
        start = self._planner.snap(rider.position)
        leg_pickup = self._planner.plan(start, order.res_node, avoid)
        leg_delivery = self._planner.plan(order.res_node, order.cus_node, avoid)
        return PathPlanner.route_points(start, leg_pickup + leg_delivery)

    @staticmethod
    def estimate_ticks(rider, order):
        """Estimate the ticks until the order is delivered.

        The estimate covers the rider's current distance to the restaurant,
        the street length of already queued orders, and the new order itself.

        Args:
            rider: Candidate rider.
            order: Order being evaluated.

        Returns:
            int: Estimated number of ticks.
        """
        queued = sum(o.distance for o in rider.orders)
        total = grid.manhattan(rider.position, order.res_node) + queued + order.distance
        return math.ceil(total / max(1, rider.speed))
