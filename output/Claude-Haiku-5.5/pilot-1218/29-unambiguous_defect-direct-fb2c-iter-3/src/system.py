"""System resource management: funds, rider recruitment and simulation clock."""

import json
import logging
import math
import os

import config
import globalvar
from order import OrderManager
from order_model import Order, validate_coordinates
from path_planner import PathPlanner, route_distance
from rider import STATE_IDLE, Rider

logger = logging.getLogger("dispatch")


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    All shared state lives in :mod:`globalvar`. The manager keeps only
    helper objects, so a fresh instance created by :func:`init_system` sees
    the same state.
    """

    def __init__(self):
        """Create the manager and its order and planning helpers."""
        self.orders = OrderManager(self)
        self.planner = PathPlanner()

    # ----- state accessors ---------------------------------------------------

    @property
    def funds(self):
        """Current system fund balance (integer, may be negative)."""
        return globalvar.get_value("funds")

    @property
    def riders(self):
        """List of all riders in the system."""
        return globalvar.get_value("riders")

    @property
    def tick(self):
        """Current simulated tick."""
        return globalvar.get_value("tick")

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running")

    @property
    def pending_orders(self):
        """Orders waiting for a rider."""
        return globalvar.get_value("pending_orders")

    def stop(self):
        """Request that the main loop terminate."""
        globalvar.set_value("running", False)

    def active_orders(self):
        """Return orders currently assigned to riders plus pending orders."""
        active = []
        for rider in self.riders:
            active.extend(rider.orders)
        active.extend(self.pending_orders)
        return active

    def all_orders(self):
        """Return completed orders (history) followed by active orders."""
        return list(globalvar.get_value("order_history")) + self.active_orders()

    # ----- recruitment -------------------------------------------------------

    def can_recruit(self):
        """Return True if funds and the rider cap allow a new rider."""
        return (len(self.riders) < config.MAX_RIDERS
                and self.funds >= config.RIDER_RECRUIT_COST)

    def recruit_rider(self):
        """Create a new rider, deduct the recruitment cost and register it.

        Returns:
            Rider: The newly recruited rider.

        Raises:
            RuntimeError: If recruitment is not currently possible.
        """
        if not self.can_recruit():
            raise RuntimeError("Recruitment not possible: insufficient funds "
                               "or rider limit reached.")
        rider_id = globalvar.get_value("rider_id_counter") + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        globalvar.set_value("funds", self.funds - config.RIDER_RECRUIT_COST)
        logger.info("Recruited rider %s at %s", rider_id, rider.position)
        return rider

    # ----- orders ------------------------------------------------------------

    def submit_order(self, raw_coords):
        """Validate, create and dispatch an order.

        Args:
            raw_coords: Four values ``[restaurant_x, restaurant_y,
                customer_x, customer_y]`` (ints or integer strings, 0-800).

        Returns:
            dict: Keys ``order_id``, ``restaurant``, ``customer``,
            ``new_rider`` (bool), ``rider_id`` (int or None), ``assigned``
            (bool), ``route`` (list of points starting at the rider's current
            position), ``distance``, ``speed``, ``estimated_ticks``.

        Raises:
            ValueError: If the coordinates are invalid.
        """
        values = validate_coordinates(raw_coords)
        order = self.orders.create_order(values[0:2], values[2:4])
        rider, new_rider = self.orders.dispatch(order)

        result = {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider,
            "rider_id": rider.rider_id if rider else None,
            "assigned": rider is not None,
            "route": [],
            "distance": 0,
            "speed": None,
            "estimated_ticks": None,
        }
        if rider is None:
            self.pending_orders.append(order)
            logger.info("Order %s queued: no rider available", order.id)
            return result

        nodes = self._preview_route(rider, order)
        distance = route_distance(nodes)
        result.update({
            "route": nodes,
            "distance": distance,
            "speed": rider.speed,
            "estimated_ticks": math.ceil(distance / rider.speed),
        })
        return result

    def _preview_route(self, rider, order):
        """Return the full pickup-then-delivery route for ``rider``."""
        leg1 = rider.plan_path(order.res_pos)
        leg2 = self.planner.plan_any(order.res_pos, order.cus_pos)
        return [rider.position] + leg1 + leg2

    # ----- simulation clock --------------------------------------------------

    def tick(self, count=1):
        """Advance the simulation by ``count`` ticks.

        Args:
            count: Number of ticks to simulate (positive integer).
        """
        for _ in range(count):
            if not self.running:
                break
            self.tick_once()

    def tick_once(self):
        """Simulate one tick: move riders, dispatch queued orders and charge
        operating costs.

        Returns:
            list[str]: Consistency issues found and repaired this tick.
        """
        now = self.tick + 1
        globalvar.set_value("tick", now)

        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %s failed at tick %s; recovering",
                                 rider.rider_id, now)
                self._recover_rider(rider)

        try:
            self.orders.assign_pending()
        except Exception:  # pylint: disable=broad-except
            logger.exception("Pending order dispatch failed at tick %s", now)

        cost = config.OPERATING_COST_PER_RIDER_TICK * len(self.riders)
        globalvar.set_value("funds", self.funds - cost)
        return self.check_consistency()

    def _recover_rider(self, rider):
        """Clamp a faulty rider to the map and reset its state."""
        rider.x = min(max(rider.x, config.COORD_MIN), config.COORD_MAX)
        rider.y = min(max(rider.y, config.COORD_MIN), config.COORD_MAX)
        rider.reset_to_idle()

    # ----- consistency -------------------------------------------------------

    def check_consistency(self):
        """Verify and repair internal state invariants.

        Repairs performed: idle-state riders with no orders are reset; an
        order listed by several riders is kept only by the first; completed
        orders are removed from rider lists; order ``rider_id`` values are
        corrected; non-pending orders are removed from the pending queue.

        Returns:
            list[str]: Human-readable descriptions of each repair.
        """
        issues = []
        seen_orders = set()
        seen_riders = set()

        for rider in self.riders:
            if rider.rider_id in seen_riders:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_riders.add(rider.rider_id)

            if rider.state != STATE_IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} active without orders")
                rider.reset_to_idle()

            kept = []
            for order in rider.orders:
                if order.status == "completed":
                    issues.append(f"completed order {order.id} still listed "
                                  f"on rider {rider.rider_id}")
                    continue
                if order.id in seen_orders:
                    issues.append(f"order {order.id} duplicated on rider "
                                  f"{rider.rider_id}")
                    continue
                seen_orders.add(order.id)
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} rider_id corrected to "
                                  f"{rider.rider_id}")
                    order.rider_id = rider.rider_id
                kept.append(order)
            rider.orders = kept

        pending = self.pending_orders
        valid_pending = []
        for order in pending:
            if order.status != "pending" or order.id in seen_orders:
                issues.append(f"order {order.id} removed from pending queue")
                continue
            valid_pending.append(order)
        pending[:] = valid_pending

        for issue in issues:
            logger.warning("Consistency repair: %s", issue)
        return issues

    # ----- persistence -------------------------------------------------------

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "tick": self.tick,
            "funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter"),
            "running": self.running,
            "parameters": {name: getattr(config, name)
                           for name in config.TUNABLE_NAMES},
            "riders": [r.to_dict() for r in self.riders],
            "pending_orders": [o.to_dict() for o in self.pending_orders],
            "order_history": [o.to_dict()
                              for o in globalvar.get_value("order_history")],
        }

    def save_state(self, path):
        """Write the system snapshot to a JSON file atomically.

        Args:
            path: Destination file path.

        Returns:
            str: The path written.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("System state saved to %s", path)
        return path


def init_system():
    """Initialise global variables and create the system manager.

    Sets the starting funds, an empty rider list, the rider ID counter at 0,
    the running flag, the simulated clock at 0, the 800x800 map size and empty
    order queues.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()  # pylint: disable=protected-access
    globalvar.set_value("funds", config.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("map_size", config.MAP_SIZE)
    globalvar.set_value("order_history", [])
    globalvar.set_value("pending_orders", [])
    logger.info("System initialised with funds %s", config.INITIAL_FUNDS)
    return SystemManager()
