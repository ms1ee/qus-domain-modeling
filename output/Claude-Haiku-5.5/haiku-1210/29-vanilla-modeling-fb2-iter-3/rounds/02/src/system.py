"""System orchestration: funds, rider pool, simulated clock and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional

import config
import globalvar
from order import OrderManager
from order_model import Order
from path_planner import PathPlanner, Route
from rider import Rider

logger = logging.getLogger(__name__)

_MANAGER: Optional["SystemManager"] = None


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    All mutable state is stored in :mod:`globalvar`; the properties below are
    thin accessors so that every module sees the same values.
    """

    def __init__(self) -> None:
        """Create the manager with its order manager and path planner."""
        self.order_manager = OrderManager()
        self.path_planner = PathPlanner()

    # ----- state accessors -------------------------------------------------
    @property
    def funds(self) -> int:
        """System funds (may be negative)."""
        return int(globalvar.get_value("funds", 0))

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """Dynamic list of riders."""
        return globalvar.get_value("riders", [])

    @property
    def rider_id_counter(self) -> int:
        """Last issued rider ID."""
        return int(globalvar.get_value("rider_id_counter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value: int) -> None:
        globalvar.set_value("rider_id_counter", int(value))

    @property
    def running(self) -> bool:
        """Main loop control flag."""
        return bool(globalvar.get_value("running", True))

    @running.setter
    def running(self, value: bool) -> None:
        globalvar.set_value("running", bool(value))

    @property
    def simulated_time(self) -> int:
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    @simulated_time.setter
    def simulated_time(self, value: int) -> None:
        globalvar.set_value("simulated_time", int(value))

    # ----- rider management ------------------------------------------------
    def get_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def idle_rider_count(self) -> int:
        """Number of riders that are idle and have no orders."""
        return sum(1 for r in self.riders
                   if r.state == config.STATE_IDLE and not r.orders)

    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds allow.

        Returns:
            The new rider, or None if funds are below the recruitment threshold.
        """
        cost = int(globalvar.get_value("recruit_cost", config.RECRUIT_COST))
        min_funds = int(globalvar.get_value("recruit_min_funds",
                                            config.RECRUIT_MIN_FUNDS))
        if self.funds < min_funds:
            logger.info("Recruitment skipped: funds %d < %d", self.funds, min_funds)
            return None
        self.funds = self.funds - cost
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider R%d (cost %d)", rider.rider_id, cost)
        return rider

    def maybe_recruit(self) -> Optional[Rider]:
        """Recruit one rider when pending orders exceed idle riders.

        Returns:
            The new rider or None.
        """
        pending = len(self.order_manager.pending_orders)
        if pending > self.idle_rider_count():
            return self.recruit_rider()
        return None

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no orders.

        Returns:
            True if the rider was removed.
        """
        rider = self.get_rider(rider_id)
        if rider is None or rider.orders or rider.state != config.STATE_IDLE:
            return False
        self.riders.remove(rider)
        return True

    # ----- orders and simulation -------------------------------------------
    def accept_order(self, res_x: int, res_y: int,
                     cus_x: int, cus_y: int) -> Dict[str, Any]:
        """Create an order, recruit if needed and dispatch it.

        Returns:
            Dictionary with keys ``order``, ``new_rider`` (Rider or None),
            ``rider`` (assigned Rider or None) and ``route`` (Route or None).
        """
        order = self.order_manager.create_order(res_x, res_y, cus_x, cus_y)
        new_rider = self.maybe_recruit()
        assigned = self.order_manager.dispatch_pending()
        rider = None
        for assigned_order, assigned_rider in assigned:
            if assigned_order is order:
                rider = assigned_rider
        route = self._build_route(rider, order) if rider is not None else None
        return {"order": order, "new_rider": new_rider,
                "rider": rider, "route": route}

    def _build_route(self, rider: Rider, order: Order) -> Route:
        """Build the full rider -> restaurant -> customer route."""
        to_pickup = self.path_planner.plan(rider.position, order.res_pos)
        to_customer = self.path_planner.plan(order.res_pos, order.cus_pos)
        return Route(to_pickup.waypoints + to_customer.waypoints[1:])

    def tick(self) -> None:
        """Advance the simulation by one unit of time."""
        self.simulated_time = self.simulated_time + 1
        self.order_manager.dispatch_pending()
        if self.order_manager.pending_orders:
            self.maybe_recruit()
            self.order_manager.dispatch_pending()
        for rider in list(self.riders):
            rider.move()

    def run_ticks(self, count: int) -> None:
        """Run :meth:`tick` ``count`` times."""
        for _ in range(int(count)):
            self.tick()

    # ----- consistency and recovery ----------------------------------------
    def check_consistency(self) -> List[str]:
        """Return a list of detected state inconsistencies (empty if healthy)."""
        issues: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if len(ids) != len(set(ids)):
            issues.append("duplicate rider IDs detected")
        if ids and max(ids) > self.rider_id_counter:
            issues.append("rider ID counter is behind existing rider IDs")
        for rider in self.riders:
            if not rider.orders and rider.state != config.STATE_IDLE:
                issues.append(f"R{rider.rider_id} has no orders but is {rider.state_name}")
            if rider.orders and rider.state == config.STATE_IDLE:
                issues.append(f"R{rider.rider_id} has orders but is idle")
            if not (0 <= rider.x <= config.MAP_SIZE and 0 <= rider.y <= config.MAP_SIZE):
                issues.append(f"R{rider.rider_id} is outside the map")
        return issues

    def repair(self) -> List[str]:
        """Repair common state inconsistencies.

        Returns:
            Descriptions of the repairs made.
        """
        fixed: List[str] = []
        ids = [r.rider_id for r in self.riders]
        if ids and max(ids) > self.rider_id_counter:
            self.rider_id_counter = max(ids)
            fixed.append("rider ID counter resynchronised")
        for rider in self.riders:
            if not rider.orders and rider.state != config.STATE_IDLE:
                rider.state = config.STATE_IDLE
                fixed.append(f"R{rider.rider_id} reset to idle")
            if rider.orders and rider.state == config.STATE_IDLE:
                rider.state = config.STATE_PICKING_UP
                fixed.append(f"R{rider.rider_id} set to picking up")
            rider.x = max(0, min(rider.x, config.MAP_SIZE))
            rider.y = max(0, min(rider.y, config.MAP_SIZE))
        return fixed

    # ----- persistence ------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the system."""
        return {
            "funds": self.funds,
            "simulated_time": self.simulated_time,
            "rider_id_counter": self.rider_id_counter,
            "recruit_cost": int(globalvar.get_value("recruit_cost", config.RECRUIT_COST)),
            "recruit_min_funds": int(globalvar.get_value(
                "recruit_min_funds", config.RECRUIT_MIN_FUNDS)),
            "rider_speed": int(globalvar.get_value("rider_speed", config.RIDER_SPEED)),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "order_ids": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.all_orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("State saved to %s", path)

    def load_config(self, path: str) -> None:
        """Load system parameters from a JSON configuration file.

        Recognised keys: funds, recruit_cost, recruit_min_funds, rider_speed.

        Args:
            path: Path to the JSON file.

        Raises:
            OSError: If the file cannot be read.
            ValueError: If the file is malformed or a value is invalid.
        """
        with open(path, "r", encoding="utf-8") as handle:
            try:
                data = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON in {path}: {exc}") from None
        if not isinstance(data, dict):
            raise ValueError("configuration root must be a JSON object")

        for key in ("funds", "recruit_cost", "recruit_min_funds", "rider_speed"):
            if key not in data:
                continue
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"'{key}' must be an integer")
            if key in ("recruit_cost", "recruit_min_funds", "rider_speed") and value < 0:
                raise ValueError(f"'{key}' must not be negative")
            if key == "funds":
                self.funds = value
            else:
                globalvar.set_value(key, value)
        logger.info("Configuration loaded from %s", path)


def init_system(config_path: Optional[str] = None) -> None:
    """Initialise global state and create the system manager.

    Args:
        config_path: Optional JSON configuration file. Invalid or missing
            files are logged and the defaults are kept.
    """
    global _MANAGER
    globalvar._init()
    _MANAGER = SystemManager()
    if config_path:
        try:
            _MANAGER.load_config(config_path)
        except (OSError, ValueError) as exc:
            logger.warning("Could not load configuration %s: %s; using defaults",
                           config_path, exc)


def get_manager() -> SystemManager:
    """Return the active :class:`SystemManager`.

    Raises:
        RuntimeError: If :func:`init_system` has not been called.
    """
    if _MANAGER is None:
        raise RuntimeError("system is not initialised; call init_system() first")
    return _MANAGER
