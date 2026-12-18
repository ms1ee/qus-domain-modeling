"""System initialisation, rider recruitment, simulation clock and persistence."""

import json
import logging

import globalvar
from config import (
    ORDER_ASSIGNED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
    RIDER_RECRUIT_COST,
    STATE_IDLE,
    STATE_PICKING_UP,
    system_parameters,
)
from order_model import Order
from rider import Rider

logger = logging.getLogger(__name__)


def init_system() -> None:
    """Initialise global state to the documented startup values.

    Sets funds to 1000, an empty rider list, rider id counter 0, the running
    flag to True and the simulated clock to 0.
    """
    globalvar._init()
    Order.reset_counter()
    logger.info("System initialised: funds=%s", globalvar.get_value("funds"))


class SystemManager:
    """Manages funds, riders, the simulation clock and state persistence."""

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def funds(self) -> int:
        """Current system funds."""
        return int(globalvar.get_value("funds", 0))

    @property
    def riders(self) -> list:
        """List of active riders."""
        return globalvar.get_value("riders")

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def is_running(self) -> bool:
        """Return the main-loop running flag."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Clear the running flag so the main loop exits."""
        globalvar.set_value("running", False)

    def idle_rider_count(self) -> int:
        """Number of riders in the idle state."""
        return sum(1 for rider in self.riders if rider.state == STATE_IDLE)

    def get_rider(self, rider_id: int):
        """Look up a rider by id.

        Args:
            rider_id: Rider identifier.

        Returns:
            Rider | None: Matching rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    # ------------------------------------------------------------------
    # Recruitment
    # ------------------------------------------------------------------
    def should_recruit(self, pending_count: int) -> bool:
        """Decide whether a new rider must be recruited.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            bool: True when funds >= 300 and pending orders exceed idle riders.
        """
        return (self.funds >= RIDER_RECRUIT_COST
                and pending_count > self.idle_rider_count())

    def recruit_rider(self) -> Rider:
        """Create a new rider and deduct the recruitment cost.

        Returns:
            Rider: The newly recruited rider.

        Raises:
            ValueError: If funds are insufficient.
        """
        if self.funds < RIDER_RECRUIT_COST:
            raise ValueError("insufficient funds to recruit a rider")
        globalvar.set_value("funds", self.funds - RIDER_RECRUIT_COST)
        counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.riders.append(rider)
        logger.info("Recruited rider #%d (funds now %d)", counter, self.funds)
        return rider

    def try_recruit(self, pending_count: int):
        """Recruit a rider when the recruitment rule is satisfied.

        Args:
            pending_count: Number of orders waiting for a rider.

        Returns:
            Rider | None: The new rider, or None if no recruitment happened.
        """
        if not self.should_recruit(pending_count):
            return None
        return self.recruit_rider()

    # ------------------------------------------------------------------
    # Simulation clock
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Every rider moves once. An exception raised by one rider is logged and
        that rider's path is reset, so the rest of the system keeps running.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # error recovery: keep the simulation alive
                logger.exception("Rider #%d failed during tick; resetting path",
                                 rider.rider_id)
                rider.path = []

    # ------------------------------------------------------------------
    # Consistency checks
    # ------------------------------------------------------------------
    def check_consistency(self, repair: bool = False) -> list:
        """Verify that riders and orders reference each other correctly.

        Args:
            repair: When True, obvious inconsistencies are corrected.

        Returns:
            list: Human readable descriptions of the issues found.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen_ids.add(rider.rider_id)

            if rider.orders and rider.state == STATE_IDLE:
                issues.append(f"rider #{rider.rider_id} has orders but is idle")
                if repair:
                    rider.state = STATE_PICKING_UP
                    rider.orders[0].set_status(ORDER_PICKING_UP)
            if not rider.orders and rider.state != STATE_IDLE:
                issues.append(f"rider #{rider.rider_id} has no orders but is not idle")
                if repair:
                    rider.state = STATE_IDLE
                    rider.path = []
                    rider.special_case = False
            for order in list(rider.orders):
                if order.status == "completed":
                    issues.append(f"completed order #{order.id} still on rider #{rider.rider_id}")
                    if repair:
                        rider.orders.remove(order)

        held = {order.id for rider in self.riders for order in rider.orders}
        for order in globalvar.get_value("orders") or []:
            if order.status in (ORDER_ASSIGNED, ORDER_PICKING_UP, ORDER_DELIVERING):
                if order.id not in held:
                    issues.append(f"order #{order.id} is {order.status} but held by no rider")
                    if repair:
                        order.status = ORDER_PENDING
                        order.rider_id = None
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Snapshot and persistence
    # ------------------------------------------------------------------
    def snapshot(self) -> dict:
        """Return a summary of the current system state.

        Returns:
            dict: Funds, tick and per-rider information.
        """
        return {
            "funds": self.funds,
            "tick": self.tick,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "state": r.state,
                    "state_name": r.state_name,
                    "order_ids": [o.id for o in r.orders],
                    "special_case": r.special_case,
                    "speed": r.speed,
                }
                for r in self.riders
            ],
        }

    def save_state(self, path: str) -> None:
        """Write parameters, funds, riders and order history to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = {
            "params": system_parameters(),
            "funds": self.funds,
            "tick": self.tick,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in globalvar.get_value("orders") or []],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore funds, riders and orders from a JSON file written by save_state.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the JSON content is malformed.
        """
        with open(path, encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid state file: {exc}") from exc

        orders = [Order.from_dict(od) for od in data.get("orders", [])]
        orders_by_id = {order.id: order for order in orders}
        riders = [Rider.from_dict(rd, orders_by_id) for rd in data.get("riders", [])]

        globalvar.set_value("funds", int(data.get("funds", 0)))
        globalvar.set_value("tick", int(data.get("tick", 0)))
        globalvar.set_value("rider_id_counter", int(data.get("rider_id_counter", 0)))
        globalvar.set_value("riders", riders)
        globalvar.set_value("orders", orders)
        self.check_consistency(repair=True)
        logger.info("State loaded from %s", path)
