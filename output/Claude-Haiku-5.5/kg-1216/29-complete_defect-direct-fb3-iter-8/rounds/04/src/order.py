"""Order assignment: closest-rider selection and order orchestration."""

import logging

import config
import globalvar
from order_model import COMPLETED, Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.assignment")


def find_best_rider_for_order(order):
    """Choose the rider that should receive ``order``.

    The primary criterion is the closest rider (Manhattan distance from the
    rider to the restaurant). To balance load between riders, each order a
    rider already holds adds ``load_penalty`` to its score. Ties are broken by
    the lower rider ID.

    Args:
        order: The :class:`order_model.Order` to be assigned.

    Returns:
        The selected :class:`rider.Rider`, or None if no riders exist.
    """
    riders = globalvar.get_value("riders")
    penalty = int(config.SETTINGS["load_penalty"])
    best = None
    best_key = None
    for rider in riders:
        distance = PathPlanner.manhattan(rider.position, order.res_pos)
        score = distance + penalty * len(rider.orders)
        key = (score, distance, rider.rider_id)
        if best_key is None or key < best_key:
            best = rider
            best_key = key
    return best


class OrderManager:
    """Creates, assigns and executes orders."""

    def create_order(self, res_pos, cus_pos) -> Order:
        """Create and register a new order.

        Args:
            res_pos: ``[x, y]`` restaurant position.
            cus_pos: ``[x, y]`` customer position.

        Returns:
            The created :class:`Order`.

        Raises:
            ValueError: If the positions are invalid.
        """
        return Order(res_pos, cus_pos)

    def assign(self, order: Order):
        """Assign ``order`` to the best available rider.

        Args:
            order: A pending order.

        Returns:
            The rider that received the order.

        Raises:
            RuntimeError: If there are no riders to assign to.
        """
        rider = find_best_rider_for_order(order)
        if rider is None:
            raise RuntimeError("no riders available to take the order")
        order.assign_to(rider.rider_id)
        logger.info("Dispatched order %d to rider %d", order.id,
                    rider.rider_id)
        return rider

    def execute(self, system, order: Order) -> list:
        """Advance the simulation until ``order`` is delivered.

        Every tick moves all riders, so concurrent deliveries progress
        together. The assigned rider's positions are recorded.

        Args:
            system: The :class:`system.SystemManager` driving the clock.
            order: The assigned order.

        Returns:
            List of ``(x, y)`` positions visited by the assigned rider,
            starting with its position before the first tick.

        Raises:
            RuntimeError: If the order is not delivered within the tick limit.
        """
        rider = system.get_rider(order.rider_id)
        if rider is None:
            raise LookupError(f"rider {order.rider_id} does not exist")
        trail = [rider.position]
        limit = int(config.SETTINGS["max_ticks_per_order"])
        ticks = 0
        while order.status != COMPLETED and ticks < limit:
            system.tick()
            ticks += 1
            trail.append(rider.position)
        if order.status != COMPLETED:
            raise RuntimeError(
                f"order {order.id} not delivered within {limit} ticks")
        return trail
