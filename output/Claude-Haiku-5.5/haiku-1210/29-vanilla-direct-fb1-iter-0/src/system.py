"""System management: funds, rider recruitment, ticks and persistence."""

import json
import logging

import constants as C
import globalvar
from order import OrderManager
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def init_system():
    """Initialise global state and return a ready SystemManager.

    Returns:
        A SystemManager instance.
    """
    globalvar._init()
    manager = SystemManager()
    logger.info("System initialised with funds %s", manager.funds)
    return manager


class SystemManager:
    """Coordinates funds, riders, orders and the simulation clock."""

    def __init__(self):
        """Create the manager with a fresh order manager."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self):
        """Current fund balance (integer, may be negative)."""
        return globalvar.get_value("funds", C.INITIAL_FUNDS)

    @funds.setter
    def funds(self, value):
        globalvar.set_value("funds", int(value))

    @property
    def riders(self):
        """The dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def time(self):
        """Current simulation tick."""
        return globalvar.get_value("time", 0)

    def is_running(self):
        """Return the system running flag."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def idle_riders(self):
        """Return riders that are idle and have no queued orders."""
        return [r for r in self.riders if r.is_idle()]

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def create_rider(self):
        """Recruit a new rider, charging the recruitment cost.

        Returns:
            The newly created Rider.
        """
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self.funds = self.funds - C.RECRUIT_COST
        logger.info("Recruited rider %d (funds now %d)", rider_id, self.funds)
        return rider

    def maybe_recruit(self, pending_count):
        """Recruit a rider when funds allow and demand exceeds idle riders.

        Args:
            pending_count: Number of pending orders.

        Returns:
            The new Rider, or None when no recruitment happened.
        """
        if self.funds >= C.RECRUIT_THRESHOLD and \
                pending_count > len(self.idle_riders()):
            return self.create_rider()
        return None

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------
    def submit_order(self, res_pos, cus_pos):
        """Create an order, possibly recruit a rider, and dispatch it.

        Args:
            res_pos: Restaurant ``(x, y)``.
            cus_pos: Customer ``(x, y)``.

        Returns:
            Dict with keys "order" (Order), "rider" (Rider or None),
            "new_rider" (the recruited Rider or None).
        """
        order = self.orders.create_order(res_pos, cus_pos)
        new_rider = self.maybe_recruit(len(self.orders.pending_orders()))
        rider = self.orders.dispatch_order(order)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self):
        """Advance the simulation by one unit of time.

        Every rider moves once. Errors in one rider are logged and do not
        stop the remaining riders, which provides error recovery.
        """
        globalvar.set_value("time", self.time + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - keep simulation running
                logger.exception("Rider %d failed during tick",
                                 rider.rider_id)
        self.orders.dispatch_pending()

    def run_ticks(self, count):
        """Advance the simulation by ``count`` ticks."""
        for _ in range(int(count)):
            self.tick()

    # ------------------------------------------------------------------
    # Consistency
    # ------------------------------------------------------------------
    def check_consistency(self):
        """Verify internal invariants.

        Returns:
            List of human readable problem descriptions (empty when OK).
        """
        problems = []
        if not isinstance(self.funds, int):
            problems.append("funds is not an integer")
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            problems.append("duplicate rider ids")
        for rider in self.riders:
            for order in rider.orders:
                if order.status == "completed":
                    problems.append(
                        f"rider {rider.rider_id} holds completed order "
                        f"{order.id}")
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} rider mismatch on rider "
                        f"{rider.rider_id}")
            if rider.state == C.STATE_IDLE and any(
                    o.status in ("picking_up", "delivering")
                    for o in rider.orders):
                problems.append(
                    f"rider {rider.rider_id} idle with active order")
        return problems

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def save_state(self, path):
        """Write system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "version": C.STATE_FILE_VERSION,
            "parameters": {
                "initial_funds": C.INITIAL_FUNDS,
                "recruit_threshold": C.RECRUIT_THRESHOLD,
                "recruit_cost": C.RECRUIT_COST,
                "rider_speed": C.RIDER_SPEED,
                "map_size": C.MAP_SIZE,
                "cell_size": C.CELL_SIZE,
            },
            "funds": self.funds,
            "time": self.time,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "order_id_counter": globalvar.get_value("order_id_counter", 0),
            "orders": [o.to_dict() for o in self.orders.all_orders()],
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "log": r.log,
                    "history": r.history,
                }
                for r in self.riders
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path):
        """Restore system state from a JSON file written by ``save_state``.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        with open(path, encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON: {exc}") from exc
        if not isinstance(data, dict) or "riders" not in data:
            raise ValueError("state file has no rider information")

        orders_by_id = {}
        all_orders = []
        pending = []
        for od in data.get("orders", []):
            order = Order.from_dict(od)
            orders_by_id[order.id] = order
            all_orders.append(order)
            if order.status == "pending":
                pending.append(order)

        riders = []
        for rd in data.get("riders", []):
            rider = Rider(rd["rider_id"], rd["x"], rd["y"], rd["speed"])
            rider.state = int(rd.get("state", 0))
            rider.special_case = bool(rd.get("special_case", False))
            rider.log = list(rd.get("log", []))
            rider.history = list(rd.get("history", []))
            rider.orders = [orders_by_id[i] for i in rd.get("order_ids", [])
                            if i in orders_by_id]
            if rider.orders:
                if rider.state == C.STATE_PICKING_UP:
                    rider.route = rider_plan(rider, rider.orders[0].res_pos)
                elif rider.state == C.STATE_DELIVERING:
                    rider.route = rider_plan(rider, rider.orders[0].cus_pos)
            riders.append(rider)

        globalvar.set_value("funds", int(data.get("funds", C.INITIAL_FUNDS)))
        globalvar.set_value("time", int(data.get("time", 0)))
        globalvar.set_value("rider_id_counter",
                            int(data.get("rider_id_counter", 0)))
        globalvar.set_value("order_id_counter",
                            int(data.get("order_id_counter", 0)))
        globalvar.set_value("orders", all_orders)
        globalvar.set_value("pending_orders", pending)
        globalvar.set_value("riders", riders)
        globalvar.set_value("running", True)
        logger.info("State loaded from %s", path)


def rider_plan(rider, goal):
    """Plan a route for ``rider`` towards ``goal`` (helper for loading)."""
    from path_planner import PathPlanner
    return PathPlanner().plan(rider.position, goal)
