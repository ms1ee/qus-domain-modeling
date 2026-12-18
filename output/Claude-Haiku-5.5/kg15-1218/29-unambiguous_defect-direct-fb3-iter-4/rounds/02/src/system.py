"""System manager: funds, rider pool, dispatch and simulated clock."""

import json
import logging

import config as cfg
import globalvar
from order import NoRiderAvailableError, OrderManager
from rider import IDLE, Rider

LOGGER = logging.getLogger("fooddispatch.system")


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create the manager with a fresh order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self):
        """Return the current system fund balance.

        Returns:
            int: Fund balance (may be negative).
        """
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """Return the rider list.

        Returns:
            list[Rider]: All riders in the pool.
        """
        return globalvar.get_value("riders")

    @property
    def running(self):
        """Return the main-loop running flag.

        Returns:
            bool: True while the system is running.
        """
        return globalvar.get_value("running", False)

    @property
    def tick_count(self):
        """Return the current simulated tick.

        Returns:
            int: Tick counter.
        """
        return globalvar.get_value("tick", 0)

    def can_recruit(self):
        """Return True if a new rider can be afforded and the cap allows it.

        Returns:
            bool: Recruitment feasibility.
        """
        return (len(self.riders) < cfg.MAX_RIDERS
                and self.funds >= cfg.RIDER_RECRUIT_COST)

    def recruit_rider(self):
        """Recruit a new rider, deducting the recruitment cost.

        Returns:
            Rider | None: The new rider, or None if recruitment is not
            possible.
        """
        if not self.can_recruit():
            return None
        new_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        globalvar.set_value("funds", self.funds - cfg.RIDER_RECRUIT_COST)
        rider = Rider(new_id)
        self.riders.append(rider)
        LOGGER.info("Recruited rider %s", new_id)
        return rider

    def idle_riders(self):
        """Return riders that currently have no assigned orders.

        Returns:
            list[Rider]: Available riders.
        """
        return [r for r in self.riders if r.is_available()]

    def dispatch_order(self, order):
        """Assign an order, recruiting a rider first if none is idle.

        Args:
            order (Order): Order to dispatch.

        Returns:
            Rider: The rider that received the order.

        Raises:
            NoRiderAvailableError: If no rider exists and none can be recruited.
        """
        if not self.idle_riders():
            self.recruit_rider()
        return self.order_manager.assign_order(order)

    def tick(self):
        """Advance the simulation by one tick and move every rider.

        Returns:
            int: The new tick value.
        """
        if not self.running:
            return self.tick_count
        globalvar.set_value("tick", self.tick_count + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # Recovery: keep the rest of the fleet running.
                LOGGER.exception("Error moving rider %s", rider.rider_id)
                rider.reset_to_safe_state()
        return self.tick_count

    def stop(self):
        """Stop the main loop."""
        globalvar.set_value("running", False)

    def check_consistency(self):
        """Check internal invariants and report any violations.

        Returns:
            list[str]: Human-readable problem descriptions (empty if healthy).
        """
        problems = []
        if not isinstance(self.funds, int):
            problems.append("system funds is not an integer")
        if len(self.riders) > cfg.MAX_RIDERS:
            problems.append("rider count exceeds MAX_RIDERS")
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state == IDLE and any(
                    o.status in ("picking_up", "delivering")
                    for o in rider.orders):
                problems.append(
                    f"rider {rider.rider_id} is idle with active orders")
            if rider.state != IDLE and not rider.orders:
                problems.append(
                    f"rider {rider.rider_id} is busy without orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} not bound to rider "
                        f"{rider.rider_id}")
        return problems

    def save_snapshot(self, path=cfg.DEFAULT_SNAPSHOT_PATH):
        """Write the system state (parameters, riders, orders) as JSON.

        Args:
            path (str): Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "tick": self.tick_count,
            "funds": self.funds,
            "parameters": cfg.get_parameters(),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "order_ids": [o.id for o in r.orders],
                    "completed_order_ids": [o.id for o in r.completed_orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders")],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        LOGGER.info("Snapshot written to %s", path)


def init_system():
    """Initialise global variables and return a new system manager.

    Sets funds, rider list, rider id counter, running flag, simulated tick
    and order list to their startup values.

    Returns:
        SystemManager: The initialised system manager.
    """
    globalvar._init()
    globalvar.set_value("funds", cfg.INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    LOGGER.info("System initialised with funds %s", cfg.INITIAL_FUNDS)
    return SystemManager()
