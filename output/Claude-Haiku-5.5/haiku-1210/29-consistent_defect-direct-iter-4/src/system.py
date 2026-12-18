"""Core system manager: funds, rider recruitment, dispatch and persistence."""

import json
import logging

import config
import globalvar
from order import OrderManager
from order_model import ORDER_ASSIGNED, ORDER_COMPLETED, ORDER_PENDING, Order
from rider import Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Manages system funds, the rider pool, the simulation clock and state."""

    # ----------------------------------------------------------- properties
    @property
    def funds(self):
        """Current system fund balance (may be negative)."""
        return globalvar.get_value("system_funds", config.INITIAL_FUNDS)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("system_funds", int(value))

    @property
    def riders(self):
        """The dynamic list of riders."""
        return globalvar.get_value("riders")

    @property
    def current_tick(self):
        """Current simulation tick."""
        return globalvar.get_value("current_tick", 0)

    @property
    def running(self):
        """Main loop running flag."""
        return globalvar.get_value("running", True)

    def shutdown(self):
        """Request that the main loop stops."""
        globalvar.set_value("running", False)
        logger.info("system shutdown requested")

    # --------------------------------------------------------------- riders
    def idle_riders(self):
        """Return riders whose state is idle."""
        return [r for r in self.riders if r.state == config.STATE_IDLE]

    def get_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def should_recruit(self, pending_count):
        """Decide whether a new rider should be recruited.

        Recruitment happens when funds >= 300 and the number of pending
        orders exceeds the number of idle riders.
        """
        return (self.funds >= config.RECRUIT_FUND_THRESHOLD
                and pending_count > len(self.idle_riders()))

    def recruit_rider(self):
        """Create a new idle rider and deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        counter = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        self.funds = self.funds - config.RECRUIT_COST
        logger.info("recruited rider %s; funds now %s", counter, self.funds)
        return rider

    # ------------------------------------------------------------- dispatch
    def dispatch(self, order_manager):
        """Assign every pending order, recruiting riders when required.

        Args:
            order_manager: OrderManager holding the pending queue.

        Returns:
            Number of riders recruited during this dispatch.
        """
        recruited = 0
        while order_manager.pending_orders():
            pending = order_manager.pending_orders()
            if self.should_recruit(len(pending)):
                self.recruit_rider()
                recruited += 1
            if order_manager.assign(pending[0]) is None:
                break
        return recruited

    # ------------------------------------------------------------ simulation
    def tick(self):
        """Advance the simulation by one unit of time and move all riders."""
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            rider.move()
        return self.current_tick

    def run_until_order(self, order, max_ticks=config.MAX_TICKS_PER_ORDER):
        """Advance time until ``order`` is delivered.

        Args:
            order: An assigned order.
            max_ticks: Safety limit for the simulation.

        Returns:
            List of (x, y) positions visited by the assigned rider, starting
            with its position before the first tick.

        Raises:
            RuntimeError: If the order is unassigned or does not complete.
        """
        rider = self.get_rider(order.rider_id)
        if rider is None:
            raise RuntimeError(f"order {order.id} has no assigned rider")
        trace = [rider.position]
        ticks = 0
        while order.status != ORDER_COMPLETED:
            if ticks >= max_ticks:
                raise RuntimeError(
                    f"order {order.id} did not complete within {max_ticks} ticks")
            self.tick()
            ticks += 1
            trace.append(rider.position)
        return trace

    # ----------------------------------------------------------- consistency
    def check_consistency(self):
        """Check system invariants and return a list of problem descriptions."""
        issues = []
        if not isinstance(self.funds, int):
            issues.append("system funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state == config.STATE_IDLE and active:
                issues.append(f"rider {rider.rider_id} is idle with active orders")
            if rider.state != config.STATE_IDLE and not active:
                issues.append(f"rider {rider.rider_id} is busy without orders")
        for order in globalvar.get_value("all_orders"):
            if order.status == ORDER_ASSIGNED and self.get_rider(order.rider_id) is None:
                issues.append(f"order {order.id} assigned to missing rider")
        return issues

    def repair(self):
        """Fix common inconsistencies and return the number of fixes applied."""
        fixes = 0
        for rider in self.riders:
            active = rider.active_orders()
            if rider.state == config.STATE_IDLE and active:
                rider.state = config.STATE_PICKING_UP
                rider.record("accepted_order", active[0].id)
                fixes += 1
            elif rider.state != config.STATE_IDLE and not active:
                rider.state = config.STATE_IDLE
                rider.special_case = False
                fixes += 1
        pending = globalvar.get_value("pending_orders")
        for order in globalvar.get_value("all_orders"):
            if order.status == ORDER_ASSIGNED and self.get_rider(order.rider_id) is None:
                order.status = ORDER_PENDING
                order.rider_id = None
                if order not in pending:
                    pending.append(order)
                fixes += 1
        if fixes:
            logger.warning("repaired %s inconsistencies", fixes)
        return fixes

    # ----------------------------------------------------------- persistence
    def to_dict(self):
        """Return the full system state as a JSON-compatible dictionary."""
        return {
            "version": 1,
            "parameters": {
                "initial_funds": config.INITIAL_FUNDS,
                "recruit_fund_threshold": config.RECRUIT_FUND_THRESHOLD,
                "recruit_cost": config.RECRUIT_COST,
                "rider_speed": config.RIDER_SPEED,
                "map_size": config.MAP_SIZE,
                "cell_size": config.CELL_SIZE,
            },
            "system_funds": self.funds,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "current_tick": self.current_tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("all_orders")],
            "pending_order_ids": [o.id for o in globalvar.get_value("pending_orders")],
        }

    def save_state(self, path=config.DEFAULT_STATE_FILE):
        """Write the system state to a JSON file."""
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)

    def load_state(self, path=config.DEFAULT_STATE_FILE):
        """Replace the current state with the contents of a JSON file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is malformed.
        """
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        required = ("system_funds", "riders", "orders", "pending_order_ids")
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"state file missing keys: {', '.join(missing)}")

        orders = {}
        all_orders = []
        for order_data in data["orders"]:
            order = Order.from_dict(order_data)
            orders[order.id] = order
            all_orders.append(order)
        riders = [Rider.from_dict(rd, orders) for rd in data["riders"]]
        pending = [orders[i] for i in data["pending_order_ids"] if i in orders]

        globalvar.set_value("system_funds", int(data["system_funds"]))
        globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
        globalvar.set_value("current_tick", int(data.get("current_tick", 0)))
        globalvar.set_value("riders", riders)
        globalvar.set_value("all_orders", all_orders)
        globalvar.set_value("pending_orders", pending)
        fixes = self.repair()
        logger.info("state loaded from %s (%s repairs)", path, fixes)


def init_system():
    """Initialise global variables and return a ready SystemManager.

    Sets system funds to 1000, an empty rider list, rider ID counter 0 and
    the running state to True.
    """
    globalvar._init()
    manager = SystemManager()
    logger.info("system initialised with funds %s", manager.funds)
    return manager


__all__ = ["SystemManager", "init_system", "OrderManager"]
