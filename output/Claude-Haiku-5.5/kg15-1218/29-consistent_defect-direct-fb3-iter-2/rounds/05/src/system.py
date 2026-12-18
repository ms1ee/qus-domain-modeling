"""System manager: funds, rider recruitment, simulation clock and persistence."""

import json
import logging
import os

import globalvar
from globalvar import get_value, set_value
from order import OrderManager
from rider import Rider, STATE_IDLE, STATE_PICKING_UP
from order_model import ACTIVE_STATUSES, STATUS_PENDING

logger = logging.getLogger("dispatch.system")

INITIAL_FUNDS = 1000
RECRUIT_THRESHOLD = 300
RECRUIT_COST = 500


class SystemManager:
    """Coordinates riders, orders, funds and the simulation clock.

    Attributes:
        order_manager: OrderManager used for order creation and assignment.
        recruit_threshold: Minimum funds required to recruit a rider.
        recruit_cost: Funds deducted per recruited rider.
    """

    def __init__(self):
        """Create a system manager with default parameters."""
        self.order_manager = OrderManager()
        self.recruit_threshold = RECRUIT_THRESHOLD
        self.recruit_cost = RECRUIT_COST

    @property
    def funds(self):
        """Current system fund balance."""
        return get_value("funds", 0)

    @property
    def tick_count(self):
        """Current simulated time in ticks."""
        return get_value("tick", 0)

    def riders(self):
        """Return the list of all riders."""
        return get_value("riders") or []

    def find_rider(self, rider_id):
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders():
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_riders(self):
        """Return riders in the idle state with no active orders."""
        return [r for r in self.riders()
                if r.state == STATE_IDLE and not r.active_orders()]

    def create_rider(self):
        """Create a rider unconditionally, deducting the recruitment cost.

        The spawn event is recorded in the new rider's log.

        Returns:
            The new Rider.
        """
        counter = get_value("rider_id_counter", 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter, log_spawn=True)
        self.riders().append(rider)
        set_value("funds", self.funds - self.recruit_cost)
        logger.info("Recruited rider %s (funds now %s)", counter, self.funds)
        return rider

    def try_recruit(self):
        """Recruit a rider if funds and pending demand justify it.

        Trigger: funds >= threshold and pending orders > idle riders.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.funds < self.recruit_threshold:
            return None
        pending = len(get_value("pending_orders", []))
        if pending <= len(self.idle_riders()):
            return None
        return self.create_rider()

    def remove_rider(self, rider_id):
        """Release an idle rider from the roster.

        Returns:
            True if the rider was removed, False otherwise.
        """
        rider = self.find_rider(rider_id)
        if rider is None or rider.active_orders():
            return False
        self.riders().remove(rider)
        logger.info("Removed rider %s", rider_id)
        return True

    def tick(self):
        """Advance the simulation by one tick.

        Order: advance clock, move every rider (with per-rider error
        recovery), attempt recruitment, then assign pending orders.
        """
        set_value("tick", self.tick_count + 1)
        for rider in list(self.riders()):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Error moving rider %s; recovering",
                                 rider.rider_id)
                self._recover_rider(rider)
        self.try_recruit()
        self.order_manager.assign_pending()

    def _recover_rider(self, rider):
        """Re-synchronise a rider's state after an unexpected error."""
        rider.special_case = False
        rider.state = (STATE_PICKING_UP if rider.active_orders()
                       else STATE_IDLE)

    def run_until_order_done(self, order, max_ticks=500):
        """Run ticks until ``order`` is completed or ``max_ticks`` elapse.

        Returns:
            Number of ticks simulated by this call.
        """
        ticks = 0
        while order.status != "completed" and ticks < max_ticks:
            self.tick()
            ticks += 1
        return ticks

    def check_consistency(self):
        """Verify cross-module invariants.

        Returns:
            List of human-readable problem descriptions (empty when healthy).
        """
        problems = []
        riders = self.riders()
        rider_ids = [r.rider_id for r in riders]
        if len(rider_ids) != len(set(rider_ids)):
            problems.append("duplicate rider ids detected")
        known = set(rider_ids)
        for order in get_value("orders", []):
            if order.status in ACTIVE_STATUSES and order.rider_id not in known:
                problems.append(
                    f"order {order.id} assigned to missing rider "
                    f"{order.rider_id}")
            if order.status == STATUS_PENDING and order.rider_id is not None:
                problems.append(f"pending order {order.id} has a rider")
        for rider in riders:
            for order in rider.active_orders():
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} not bound to rider {rider.rider_id}")
            if rider.state != STATE_IDLE and not rider.active_orders():
                problems.append(
                    f"rider {rider.rider_id} busy without active orders")
        return problems

    def save_state(self, path):
        """Persist parameters, riders and order history as JSON.

        Args:
            path: Destination file path.
        """
        data = {
            "parameters": {
                "recruit_threshold": self.recruit_threshold,
                "recruit_cost": self.recruit_cost,
            },
            "funds": self.funds,
            "tick": self.tick_count,
            "rider_id_counter": get_value("rider_id_counter", 0),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders()
            ],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path):
        """Apply system parameters from a JSON configuration file.

        Missing keys keep their default values. Invalid files are logged and
        ignored so that the system still starts.

        Args:
            path: Path to the JSON configuration file.

        Returns:
            True if the configuration was applied.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            params = data.get("parameters", {})
            self.recruit_threshold = int(
                params.get("recruit_threshold", self.recruit_threshold))
            self.recruit_cost = int(
                params.get("recruit_cost", self.recruit_cost))
            if "initial_funds" in params:
                set_value("funds", int(params["initial_funds"]))
            return True
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            logger.warning("Ignoring invalid config %s: %s", path, exc)
            return False


def init_system(config_path=None):
    """Initialise global state and return a ready SystemManager.

    Sets funds to 1000, an empty rider list, rider id counter 0, running
    state True and tick 0. If ``config_path`` names an existing JSON file,
    its parameters are applied.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        A configured SystemManager.
    """
    globalvar._init()
    set_value("funds", INITIAL_FUNDS)
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    manager = SystemManager()
    if config_path:
        manager.load_config(config_path)
    return manager
