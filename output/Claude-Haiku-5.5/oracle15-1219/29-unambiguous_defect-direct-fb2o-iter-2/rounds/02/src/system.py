"""System-level management: funds, rider recruitment, dispatch and simulated time."""

import logging
import math

import config
import globalvar
from order import find_best_rider_for_order
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global state and return a ready SystemManager.

    Resets funds, the rider list, the rider ID counter, the running flag
    and the simulated clock to their startup values.

    Returns:
        A new SystemManager instance.
    """
    globalvar._init()
    logger.info("System initialised")
    return SystemManager()


class SystemManager:
    """Core manager for funds, riders, order dispatch and the simulation clock."""

    def __init__(self):
        self.planner = PathPlanner()

    # ----- parameters and simple state -------------------------------------
    def param(self, name):
        """Return the runtime parameter ``name``."""
        return globalvar.get_value("params")[name]

    @property
    def funds(self):
        """Current system funds (may be negative)."""
        return globalvar.get_value("funds")

    def add_funds(self, amount):
        """Add ``amount`` (may be negative) to the system funds."""
        globalvar.set_value("funds", self.funds + int(amount))

    @property
    def riders(self):
        """The live rider list."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self):
        """The simulated time in ticks."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """True while the main loop should keep running."""
        return globalvar.get_value("running", True)

    def stop(self):
        """Request the main loop to terminate."""
        globalvar.set_value("running", False)
        logger.info("System stop requested")

    # ----- riders ------------------------------------------------------------
    def _next_rider_id(self):
        """Increment and return the rider ID counter."""
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        return new_id

    def idle_riders(self):
        """Return riders with no assigned orders."""
        return [r for r in self.riders if not r.orders]

    def recruit_rider(self):
        """Recruit a new rider if the rider limit and funds allow.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.param("max_riders"):
            logger.warning("Rider limit reached; cannot recruit")
            return None
        cost = self.param("recruit_cost")
        if self.funds < cost:
            logger.warning("Insufficient funds (%s) to recruit a rider", self.funds)
            return None
        self.add_funds(-cost)
        rider = Rider(self._next_rider_id())
        self.riders.append(rider)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def ensure_capacity(self):
        """Recruit a rider when no rider is idle.

        Returns:
            The newly recruited Rider, or None if no rider was added.
        """
        if self.idle_riders():
            return None
        return self.recruit_rider()

    # ----- dispatch ----------------------------------------------------------
    def dispatch_order(self, order):
        """Assign ``order`` to the best rider and plan its route.

        Args:
            order: A registered Order in the "pending" state.

        Returns:
            Dict describing the assignment: order_id, restaurant, customer,
            new_rider (bool), new_rider_id, rider_id, speed, route, distance
            and eta_ticks (estimate).

        Raises:
            RuntimeError: If no rider is available and none can be recruited.
        """
        new_rider = self.ensure_capacity()
        best = find_best_rider_for_order(order)
        if best is None:
            raise RuntimeError("no rider is available and none can be recruited "
                               "(check system funds and the rider limit)")
        order.assign_to(best.rider_id)
        route = self.planner.plan_route(best.position,
                                        [order.res_pos, order.cus_pos])
        distance = self.planner.path_length(route)
        eta = math.ceil(distance / best.speed) if best.speed else 0
        logger.info("Order %d dispatched to rider %d (distance %d)",
                    order.id, best.rider_id, distance)
        return {
            "order_id": order.id,
            "restaurant": order.res_pos,
            "customer": order.cus_pos,
            "new_rider": new_rider is not None,
            "new_rider_id": new_rider.rider_id if new_rider else None,
            "rider_id": best.rider_id,
            "speed": best.speed,
            "route": route,
            "distance": distance,
            "eta_ticks": eta,
        }

    # ----- simulation clock --------------------------------------------------
    def tick(self):
        """Advance the whole simulation by one tick.

        Every rider moves once, delivered orders pay their fee and busy
        riders incur upkeep costs.

        Returns:
            List of Order objects completed during this tick.
        """
        globalvar.set_value("tick", self.current_tick + 1)
        completed = []
        for rider in list(self.riders):
            done = rider.move()
            for order in done:
                self.add_funds(order.fee)
            completed.extend(done)
        busy = sum(1 for r in self.riders if r.orders)
        if busy:
            self.add_funds(-self.param("rider_upkeep") * busy)
        return completed

    # ----- reporting and checks ---------------------------------------------
    def snapshot(self):
        """Return a dict describing the current system state."""
        orders = globalvar.get_value("orders", [])
        riders_info = []
        for rider in self.riders:
            riders_info.append({
                "rider_id": rider.rider_id,
                "x": rider.x,
                "y": rider.y,
                "state": rider.state,
                "state_name": config.STATE_NAMES.get(rider.state, "unknown"),
                "speed": rider.speed,
                "order_count": len(rider.orders),
                "order_ids": [o.id for o in rider.orders],
            })
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_count": len(self.riders),
            "max_riders": self.param("max_riders"),
            "busy_riders": sum(1 for r in self.riders if r.orders),
            "active_orders": sum(1 for o in orders if o.status != "completed"),
            "completed_orders": sum(1 for o in orders if o.status == "completed"),
            "riders": riders_info,
        }

    def check_consistency(self):
        """Check internal invariants and return a list of problem descriptions.

        An empty list means the system state is consistent.
        """
        issues = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        for rider in self.riders:
            if not PathPlanner.is_road((rider.x, rider.y)):
                issues.append(f"rider {rider.rider_id} is off the road network")
            if rider.state == IDLE and rider.orders and \
                    rider.orders[0].status != "assigned":
                issues.append(f"rider {rider.rider_id} is idle but its order is active")
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} is busy with no orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(f"order {order.id} is held by rider {rider.rider_id} "
                                  f"but records rider {order.rider_id}")
        return issues
