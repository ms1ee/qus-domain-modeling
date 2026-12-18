"""System management: funds, rider recruitment, time advancement, persistence."""

import json
import logging
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

import globalvar
from order import OrderManager
from order_model import (
    ACTIVE_STATUSES,
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
)
from path_planner import PathPlanner
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger(__name__)


def _to_point(value: Any) -> Tuple[int, int]:
    """Convert a two-element sequence to an integer point."""
    x, y = value
    return int(x), int(y)


CONFIG_KEYS: Dict[str, Callable[[Any], Any]] = {
    "funds": int,
    "rider_speed": int,
    "recruit_cost": int,
    "recruit_threshold": int,
    "max_load": int,
    "rider_start": _to_point,
}


def init_system() -> "SystemManager":
    """Initialise global state with PRD defaults and return the system manager.

    Returns:
        A SystemManager bound to the freshly initialised global state.
    """
    globalvar._init()
    logger.info("System initialised")
    return SystemManager()


class SystemManager:
    """Manages system funds, riders, simulated time and state persistence."""

    def __init__(self) -> None:
        """Create the manager; global state must already be initialised."""
        self._planner = PathPlanner()

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    def _add_funds(self, delta: int) -> None:
        """Adjust system funds by ``delta``."""
        globalvar.set_value("funds", self.funds + delta)

    @property
    def current_tick(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    @property
    def riders(self) -> List[Rider]:
        """The dynamic rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def orders(self) -> list:
        """The list of all orders created in this session."""
        orders = globalvar.get_value("orders")
        if orders is None:
            orders = []
            globalvar.set_value("orders", orders)
        return orders

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None.

        Args:
            rider_id: Rider identifier.

        Returns:
            Matching Rider or None.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def can_recruit(self) -> bool:
        """Return True when funds allow recruiting a rider."""
        threshold = int(globalvar.get_value("recruit_threshold", 300))
        cost = int(globalvar.get_value("recruit_cost", 300))
        return self.funds >= threshold and self.funds >= cost

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new idle rider, deducting the recruitment cost.

        Returns:
            The new Rider, or None if funds are insufficient.
        """
        if not self.can_recruit():
            logger.info("recruitment skipped: insufficient funds (%d)", self.funds)
            return None
        rider_id = int(globalvar.get_value("rider_id_counter", 0)) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.riders.append(rider)
        self._add_funds(-int(globalvar.get_value("recruit_cost", 300)))
        logger.info("rider %d recruited, funds now %d", rider_id, self.funds)
        return rider

    def dispatch(self) -> int:
        """Assign all pending orders, recruiting riders when required.

        Returns:
            Number of orders assigned.
        """
        return OrderManager().assign_pending(self.recruit_rider)

    def advance(self, ticks: int = 1) -> None:
        """Advance the simulation by ``ticks`` units of time.

        Each tick increments the clock, moves every rider, dispatches pending
        orders, and runs a consistency check.

        Args:
            ticks: Number of ticks to simulate.
        """
        for _ in range(max(0, ticks)):
            globalvar.set_value("tick", self.current_tick + 1)
            for rider in list(self.riders):
                try:
                    rider.move()
                except Exception:  # noqa: BLE001 - recover per rider
                    logger.exception("rider %d failed to move; resetting", rider.rider_id)
                    rider.state = IDLE
                    rider.path = []
            self.dispatch()
            fixes = self.check_and_repair()
            for message in fixes:
                logger.warning("consistency repair: %s", message)

    def check_and_repair(self) -> List[str]:
        """Check and repair consistency between riders and orders.

        Orders whose ``rider_id`` is still unset (appended directly to a
        rider's list) are adopted by that rider rather than removed.

        Returns:
            Human-readable list of repairs performed (empty if consistent).
        """
        fixes: List[str] = []
        known = {r.rider_id: r for r in self.riders}

        for rider in self.riders:
            kept = []
            for order in rider.orders:
                if order.status == ORDER_COMPLETED:
                    fixes.append(f"removed completed order {order.id} from rider {rider.rider_id}")
                elif order.rider_id is not None and order.rider_id != rider.rider_id:
                    fixes.append(f"removed stale order {order.id} from rider {rider.rider_id}")
                else:
                    if order.rider_id is None:
                        order.rider_id = rider.rider_id
                    kept.append(order)
            rider.orders = kept

            active = [o for o in rider.orders if o.status in (ORDER_PICKING_UP, ORDER_DELIVERING)]
            if rider.state == IDLE and active:
                for order in active:
                    order.status = ORDER_ASSIGNED
                fixes.append(f"rider {rider.rider_id} idle with active orders; reset orders")
                active = []

            expected = IDLE
            if active:
                expected = PICKING_UP if active[0].status == ORDER_PICKING_UP else DELIVERING
            if rider.state != expected:
                fixes.append(f"rider {rider.rider_id} state {rider.state} -> {expected}")
                rider.state = expected
                rider.path = []
                if expected == PICKING_UP:
                    rider.path = self._planner.plan(rider.position, active[0].res_pos)
                elif expected == DELIVERING:
                    rider.path = self._planner.plan(rider.position, active[0].cus_pos)

        for order in self.orders:
            if order.status not in ACTIVE_STATUSES:
                continue
            owner = known.get(order.rider_id)
            if owner is None or order not in owner.orders:
                order.status = ORDER_PENDING
                order.rider_id = None
                fixes.append(f"order {order.id} had no valid rider; returned to pending")
        return fixes

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system state.

        Returns:
            Dictionary containing funds, tick, riders, and orders.
        """
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0)),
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
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders],
        }

    def save_snapshot(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        data = self.snapshot()
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        os.replace(tmp_path, path)
        logger.info("snapshot saved to %s", path)

    def load_config(self, path: str) -> bool:
        """Load system parameters from a JSON configuration file.

        Only recognised keys in ``CONFIG_KEYS`` are applied. A missing or
        malformed file leaves defaults untouched.

        Args:
            path: Path to the configuration file.

        Returns:
            True if a configuration was loaded, otherwise False.
        """
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError) as exc:
            logger.error("could not read config %s: %s", path, exc)
            return False
        if not isinstance(data, dict):
            logger.error("config %s must contain a JSON object", path)
            return False
        for key, caster in CONFIG_KEYS.items():
            if key not in data:
                continue
            try:
                value = caster(data[key])
            except (TypeError, ValueError) as exc:
                logger.error("invalid config value for %s: %s", key, exc)
                continue
            globalvar.set_value(key, value)
        logger.info("configuration loaded from %s", path)
        return True
