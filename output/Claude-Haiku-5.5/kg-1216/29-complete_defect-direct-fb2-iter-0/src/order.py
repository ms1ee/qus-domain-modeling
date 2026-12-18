"""Order creation, intelligent rider assignment and order management."""

import logging
import math

import globalvar
import system
from order_model import Order
from path_planner import PathPlanner, path_length
from rider import Rider

logger = logging.getLogger("dispatch.order")


def find_best_rider_for_order(order) -> Rider:
    """Return the rider best suited to take ``order``.

    Strategy: closest rider first. The score is the Manhattan distance from
    the rider's current position to the restaurant plus a load penalty per
    already-queued order, which balances load among riders. If no rider
    exists, a new one is recruited.

    Args:
        order: The Order that needs a rider.

    Returns:
        The selected Rider.
    """
    riders = globalvar.get_value("riders", [])
    if not riders:
        return system.recruit_rider()
    penalty = globalvar.get_param("load_penalty")
    best = None
    best_score = None
    for rider in riders:
        distance = PathPlanner.plan_multi  # placeholder to keep names bound
        distance = _manhattan(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        if best is None or score < best_score:
            best = rider
            best_score = score
    logger.info("Order %d assigned candidate rider %d (score %s)",
                order.id, best.rider_id, best_score)
    return best


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class OrderManager:
    """Handles order creation, assignment, routing estimates and queries."""

    def create_order(self, res_pos, cus_pos):
        """Create an order and register it globally.

        Args:
            res_pos: Restaurant coordinate (x, y), 0-800 integers.
            cus_pos: Customer coordinate (x, y), 0-800 integers.

        Returns:
            The created Order.
        """
        order = Order(res_pos, cus_pos)
        globalvar.get_value("orders").append(order)
        logger.info("Order %d created", order.id)
        return order

    def assign_order(self, order):
        """Assign ``order`` to the best rider.

        Appends the order to ``rider.orders`` and records the rider on the
        order.

        Args:
            order: Pending Order.

        Returns:
            The Rider that received the order.
        """
        rider = find_best_rider_for_order(order)
        rider.orders.append(order)
        order.assign_to(rider.rider_id)
        logger.info("Order %d assigned to rider %d", order.id, rider.rider_id)
        return rider

    def submit_order(self, res_pos, cus_pos):
        """Create, recruit if needed, and assign an order in one step.

        Args:
            res_pos: Restaurant coordinate (x, y).
            cus_pos: Customer coordinate (x, y).

        Returns:
            dict with keys: "order", "rider", "new_rider" (bool), "route"
            (list of waypoints), "distance" (int), "eta" (int ticks).
        """
        before = len(globalvar.get_value("riders", []))
        system.check_recruitment()
        order = self.create_order(res_pos, cus_pos)
        rider = self.assign_order(order)
        route = self.estimate_route(rider, order)
        length = path_length(rider.position, route)
        return {
            "order": order,
            "rider": rider,
            "new_rider": len(globalvar.get_value("riders", [])) > before,
            "route": route,
            "distance": length,
            "eta": self.estimate_ticks(length, rider.speed),
        }

    def estimate_route(self, rider, order):
        """Return the projected route from the rider through pickup and drop-off.

        Args:
            rider: Assigned Rider.
            order: Order being projected.

        Returns:
            List of waypoints (x, y).
        """
        return PathPlanner.plan_multi(rider.position,
                                      [order.res_pos, order.cus_pos])

    @staticmethod
    def estimate_ticks(length, speed):
        """Return the number of ticks needed to travel ``length`` units.

        Args:
            length: Total route length in units.
            speed: Rider speed in units per tick.

        Returns:
            Ceiling of length / speed (at least 0).
        """
        if speed <= 0:
            return 0
        return int(math.ceil(length / speed))

    def all_orders(self):
        """Return every order created in this session."""
        return list(globalvar.get_value("orders", []))

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.all_orders() if o.status != "completed"]
