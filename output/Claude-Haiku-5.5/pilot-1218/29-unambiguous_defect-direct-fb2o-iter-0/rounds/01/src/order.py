"""Order creation, coordinate transformation, rider assignment, and dispatch."""

import logging

from globalvar import get_value
from order_model import Order, validate_coordinates
from path_planner import PathPlanner
from rider import Rider  # noqa: F401  (used for type documentation)
from settings import CELL_SIZE, DEFAULT_CONFIG, GRID_DIM, LATTICE_STEP, MAP_SIZE

logger = logging.getLogger(__name__)


def to_grid_center(value):
    """Map a raw coordinate to the centre of its 100x100 grid cell.

    Implements ``center = (grid // 100) * 100 + 50`` with clamping so that
    boundary values (such as 800) stay inside the 8x8 grid.

    Args:
        value: Raw coordinate (0..800).

    Returns:
        int: Cell centre coordinate (50, 150, ..., 750).
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    index = min(clamped // CELL_SIZE, GRID_DIM - 1)
    return index * CELL_SIZE + CELL_SIZE // 2


def find_best_rider_for_order(order):
    """Select the most suitable rider for ``order`` (distance-first).

    The score of each rider is the street distance from its current position
    to the restaurant plus a load penalty per already-queued order, which
    balances the workload among riders. Riders at their order capacity are
    skipped.

    Args:
        order: The Order that needs a rider.

    Returns:
        Rider | None: The best rider, or None when no rider can accept the
        order at the moment.
    """
    riders = get_value("riders") or []
    config = get_value("config") or DEFAULT_CONFIG
    max_orders = config["max_orders_per_rider"]
    penalty = config["load_penalty"]
    planner = PathPlanner()

    best = None
    best_key = None
    for rider in riders:
        if len(rider.orders) >= max_orders:
            continue
        road_distance = planner.distance_units((rider.x, rider.y),
                                               order.res_pos)
        if road_distance is None:
            continue
        score = road_distance + penalty * len(rider.orders)
        key = (score, rider.rider_id)
        if best_key is None or key < best_key:
            best_key = key
            best = rider
    return best


class OrderManager:
    """Creates orders and dispatches them to riders."""

    def __init__(self, system):
        """Bind the manager to a SystemManager used for recruitment.

        Args:
            system: A system.SystemManager instance.
        """
        self.system = system

    @staticmethod
    def to_grid_point(x, y):
        """Convert raw (x, y) input into grid cell centre coordinates."""
        return to_grid_center(x), to_grid_center(y)

    def create_order(self, coords):
        """Validate input coordinates and create a registered order.

        Args:
            coords: [restaurant_x, restaurant_y, customer_x, customer_y].

        Returns:
            Order: The newly created order (appended to the global order
            list).

        Raises:
            ValueError: If the coordinates are invalid.
        """
        rx, ry, cx, cy = validate_coordinates(coords)
        order = Order(self.to_grid_point(rx, ry),
                      self.to_grid_point(cx, cy),
                      start_time=get_value("time") or 0)
        get_value("orders").append(order)
        logger.info("created order #%d", order.id)
        return order

    def dispatch(self, order):
        """Assign ``order`` to a rider, queueing it if none is available.

        Returns:
            tuple[Rider | None, Rider | None]: (assigned rider or None,
            newly recruited rider or None).
        """
        rider, recruited = self._try_assign(order)
        if rider is None:
            get_value("pending_orders").append(order)
            logger.info("order #%d queued (no rider available)", order.id)
        return rider, recruited

    def dispatch_pending(self):
        """Try to assign every queued order.

        Returns:
            list[Order]: Orders that were assigned during this call.
        """
        assigned = []
        pending = get_value("pending_orders")
        for order in list(pending):
            rider, _ = self._try_assign(order)
            if rider is not None:
                pending.remove(order)
                assigned.append(order)
        return assigned

    def _try_assign(self, order):
        """Recruit if needed, pick the best rider, and bind the order.

        Returns:
            tuple[Rider | None, Rider | None]: (assigned rider or None,
            newly recruited rider or None).
        """
        recruited = None
        if self.system.should_recruit():
            recruited = self.system.recruit_rider()
        rider = find_best_rider_for_order(order)
        if rider is None:
            return None, recruited
        order.assign_to(rider.rider_id)
        rider.orders.append(order)
        logger.info("order #%d assigned to rider #%d", order.id,
                    rider.rider_id)
        return rider, recruited
