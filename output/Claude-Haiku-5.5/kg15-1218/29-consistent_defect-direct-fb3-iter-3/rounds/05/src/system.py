"""System-level management: funds, rider recruitment, time stepping and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import globalvar
from order import OrderManager
from order_model import Order, STATUS_COMPLETED, STATUS_PENDING, reserve_order_ids
from rider import DEFAULT_SPEED, IDLE, Rider

logger = logging.getLogger(__name__)

INITIAL_FUNDS = 1000
RIDER_RECRUIT_FUNDS_THRESHOLD = 300
RIDER_RECRUIT_COST = 500
DEFAULT_STATE_FILE = "dispatch_state.json"


class SystemManager:
    """Manages funds, riders, orders and the simulated clock.

    All state is stored in the ``globalvar`` store under these keys:
    ``funds``, ``riders``, ``rider_counter``, ``running``, ``tick``, ``orders``.
    """

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.orders = OrderManager()

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("tick", 0))

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented id at (400, 400).

        Returns:
            The newly created Rider.
        """
        counter = int(globalvar.get_value("rider_counter", 0)) + 1
        globalvar.set_value("rider_counter", counter)
        rider = Rider(counter, speed=DEFAULT_SPEED)
        self.riders.append(rider)
        logger.info("Recruited rider #%s", counter)
        return rider

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        return next((r for r in self.riders if r.rider_id == rider_id), None)

    def idle_riders(self) -> List[Rider]:
        """Return riders in the idle state."""
        return [r for r in self.riders if r.state == IDLE]

    def pending_count(self) -> int:
        """Number of orders waiting for a rider."""
        return sum(
            1 for o in (globalvar.get_value("orders") or [])
            if o.status == STATUS_PENDING
        )

    def recruit_if_needed(self) -> int:
        """Recruit riders while funds allow and demand exceeds idle riders.

        Trigger: funds >= 300 and pending orders > idle riders.
        Cost: 500 per rider.

        Returns:
            Number of riders recruited.
        """
        recruited = 0
        while (
            self.funds >= RIDER_RECRUIT_FUNDS_THRESHOLD
            and self.pending_count() > len(self.idle_riders())
        ):
            self.funds = self.funds - RIDER_RECRUIT_COST
            self.create_rider()
            recruited += 1
        return recruited

    def step(self) -> List[int]:
        """Advance the simulation by one tick.

        Order of operations: advance clock, move every rider, recruit if
        needed, and dispatch pending orders.

        Returns:
            Ids of orders assigned during this tick.
        """
        globalvar.set_value("tick", self.tick + 1)
        for rider in list(self.riders):
            rider.move()
        self.recruit_if_needed()
        return self.orders.dispatch_pending()

    def run_until_idle(self, max_ticks: int = 100000) -> int:
        """Step the simulation until no rider has active orders.

        Args:
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.
        """
        executed = 0
        while executed < max_ticks and any(r.active_orders() for r in self.riders):
            self.step()
            executed += 1
        return executed

    def consistency_issues(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if healthy)."""
        issues: List[str] = []
        order_ids = {o.id for o in (globalvar.get_value("orders") or [])}
        for rider in self.riders:
            active = rider.active_orders()
            if active and rider.state == IDLE:
                issues.append(f"rider #{rider.rider_id} has orders but is idle")
            if not active and rider.state != IDLE:
                issues.append(f"rider #{rider.rider_id} has no orders but is busy")
            for order in rider.orders:
                if order.id not in order_ids:
                    issues.append(f"order #{order.id} missing from order list")
        for order in globalvar.get_value("orders") or []:
            if order.rider_id is not None and self.get_rider(order.rider_id) is None:
                issues.append(f"order #{order.id} references missing rider")
        return issues

    def repair_states(self) -> int:
        """Fix rider states so they match their active orders.

        Returns:
            Number of riders whose state was corrected.
        """
        fixed = 0
        for rider in self.riders:
            current = rider.current_order()
            if current is None:
                expected = IDLE
            elif current.picked_up:
                expected = 2
            else:
                expected = 1
            if rider.state != expected:
                rider.state = expected
                fixed += 1
        return fixed

    def save_state(self, path: str) -> None:
        """Write the system parameters, riders and orders to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data: Dict[str, Any] = {
            "params": {
                "initial_funds": INITIAL_FUNDS,
                "recruit_funds_threshold": RIDER_RECRUIT_FUNDS_THRESHOLD,
                "recruit_cost": RIDER_RECRUIT_COST,
            },
            "funds": self.funds,
            "tick": self.tick,
            "rider_counter": int(globalvar.get_value("rider_counter", 0)),
            "running": self.running,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)

    def load_state(self, path: str) -> None:
        """Restore state from a JSON file written by ``save_state``.

        Args:
            path: Source file path.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file content is invalid.
        """
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid state file: {exc}") from exc

        try:
            orders = [Order.restore(d) for d in data.get("orders", [])]
            by_id = {o.id: o for o in orders}
            riders: List[Rider] = []
            for rd in data.get("riders", []):
                rider = Rider(
                    int(rd["rider_id"]),
                    int(rd["x"]),
                    int(rd["y"]),
                    int(rd.get("speed", DEFAULT_SPEED)),
                )
                rider.state = int(rd.get("state", IDLE))
                rider.special_case = bool(rd.get("special_case", False))
                rider.log = list(rd.get("log", []))
                rider.orders = [by_id[i] for i in rd.get("order_ids", []) if i in by_id]
                riders.append(rider)
            funds = int(data.get("funds", INITIAL_FUNDS))
            tick = int(data.get("tick", 0))
            counter = int(data.get("rider_counter", 0))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"corrupted state file: {exc}") from exc

        globalvar.set_value("orders", orders)
        globalvar.set_value("riders", riders)
        globalvar.set_value("funds", funds)
        globalvar.set_value("tick", tick)
        globalvar.set_value("rider_counter", counter)
        globalvar.set_value("running", True)
        reserve_order_ids(max([o.id for o in orders], default=0))
        fixed = self.repair_states()
        if fixed:
            logger.warning("Repaired %d rider state(s) after load", fixed)
        logger.info("State loaded from %s", path)


def init_system() -> SystemManager:
    """Initialise global variables and return the system manager.

    Sets system funds to 1000, an empty rider list, rider id counter to 0,
    running state to True, the simulated clock to 0 and an empty order list.

    Returns:
        A SystemManager bound to the freshly initialised global state.
    """
    globalvar._init()
    globalvar.set_value("funds", INITIAL_FUNDS)
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("tick", 0)
    globalvar.set_value("orders", [])
    logger.info("System initialised with funds=%s", INITIAL_FUNDS)
    return SystemManager()
