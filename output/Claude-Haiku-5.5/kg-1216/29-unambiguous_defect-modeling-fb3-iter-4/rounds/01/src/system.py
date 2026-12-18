"""System orchestration: funds, riders, dispatching, ticks and persistence."""

import json
import logging
import math
import os
from typing import Any, Dict, List, Optional

import globalvar
from config import CONFIG, MAP_SIZE, load_config
from globalvar import get_value, set_value
from order import OrderManager
from path_planner import PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, orders and the simulation clock.

    Funds, the rider list, the rider ID counter, the running flag and the
    current tick are stored in :mod:`globalvar` and exposed as properties.
    """

    def __init__(self, config_path: Optional[str] = None) -> None:
        """Initialise system parameters and recruit the starting riders.

        Args:
            config_path: Optional JSON file overriding default parameters.
        """
        self.cfg = load_config(config_path)
        globalvar._init()
        set_value("funds", int(self.cfg["initial_funds"]))
        set_value("rider_id_counter", 0)
        set_value("is_running", True)
        set_value("current_tick", 0)
        set_value("riders", [])
        self.planner = PathPlanner()
        self.order_manager = OrderManager()
        for _ in range(int(self.cfg["initial_riders"])):
            if self.recruit_rider() is None:
                break
        logger.info("System initialised with %d rider(s)", len(self.riders))

    # ------------------------------------------------------------------
    # Properties backed by the global store
    # ------------------------------------------------------------------
    @property
    def riders(self) -> List[Rider]:
        """The dynamic list of riders."""
        return get_value("riders")

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return get_value("funds")

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def rider_id_counter(self) -> int:
        """Last rider ID handed out."""
        return get_value("rider_id_counter")

    @property
    def is_running(self) -> bool:
        """Main loop control flag."""
        return get_value("is_running")

    @is_running.setter
    def is_running(self, value: bool) -> None:
        set_value("is_running", bool(value))

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return get_value("current_tick")

    @property
    def rider_recruitment_cost(self) -> int:
        """Fixed cost deducted for each recruited rider."""
        return int(self.cfg["rider_recruitment_cost"])

    @property
    def completed_orders(self) -> List[Any]:
        """Orders delivered so far."""
        return get_value("completed_orders") or []

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a new rider if funds and capacity allow.

        Returns:
            The new :class:`Rider`, or ``None`` when recruitment is not
            possible.
        """
        cost = self.rider_recruitment_cost
        if self.funds < cost:
            logger.warning("Recruitment skipped: funds %d below cost %d", self.funds, cost)
            return None
        if len(self.riders) >= int(self.cfg["max_riders"]):
            logger.warning("Recruitment skipped: rider capacity reached")
            return None
        self.funds = self.funds - cost
        new_id = self.rider_id_counter + 1
        set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        logger.info("Recruited rider #%d for %d (funds now %d)", new_id, cost, self.funds)
        return rider

    def _has_idle_rider(self) -> bool:
        """Return True when at least one rider is idle."""
        return any(rider.state == IDLE and not rider.orders for rider in self.riders)

    # ------------------------------------------------------------------
    # Dispatching
    # ------------------------------------------------------------------
    def dispatch_order(self, restaurant_pos, customer_pos) -> Dict[str, Any]:
        """Create an order, recruiting a rider if needed, and assign it.

        Args:
            restaurant_pos: ``(x, y)`` restaurant coordinates in 0-800.
            customer_pos: ``(x, y)`` customer coordinates in 0-800.

        Returns:
            A dict with keys ``order``, ``rider``, ``new_rider`` (bool),
            ``route`` (list of junction tuples from the rider's start to the
            customer), ``route_length`` and ``eta_ticks``.

        Raises:
            ValueError: If a coordinate is invalid.
            RuntimeError: If no rider can take the order.
        """
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        new_rider = False
        if not self._has_idle_rider() and self.recruit_rider() is not None:
            new_rider = True
        rider = self.order_manager.assign_order(order)
        if rider is None:
            raise RuntimeError(
                f"no rider available and recruitment failed (funds {self.funds}, "
                f"cost {self.rider_recruitment_cost})"
            )
        route = self._preview_route(rider, order)
        length = PathPlanner.route_length(route)
        eta = int(math.ceil(length / rider.speed)) if length else 0
        return {
            "order": order,
            "rider": rider,
            "new_rider": new_rider,
            "route": route,
            "route_length": length,
            "eta_ticks": eta,
        }

    def _preview_route(self, rider: Rider, order) -> List[tuple]:
        """Build the route preview for ``order`` on ``rider``.

        The preview starts from the rider's next stop, or from the customer
        of its last queued order when it already has work. Queue delays are
        not included in the estimate.
        """
        prior = [o for o in rider.orders if o is not order]
        start = prior[-1].customer_pos if prior else rider.next_stop()
        to_restaurant = self.planner.plan(start, order.restaurant_pos)
        to_customer = self.planner.plan(order.restaurant_pos, order.customer_pos)
        return [tuple(start)] + to_restaurant + to_customer

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def step(self) -> int:
        """Advance the simulation by one tick.

        Each rider is moved once. Exceptions in a single rider are logged
        and the rider is reset to idle so the rest of the system keeps running.

        Returns:
            The new current tick.
        """
        set_value("current_tick", self.current_tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider #%d failed during tick; resetting", rider.rider_id)
                rider.reset_idle()
        return self.current_tick

    def check_consistency(self, repair: bool = True) -> List[str]:
        """Check the system state and optionally repair simple inconsistencies.

        Args:
            repair: When True, fix problems that can be corrected safely.

        Returns:
            Human-readable descriptions of every problem found.
        """
        issues: List[str] = []
        seen = set()
        for rider in self.riders:
            if rider.rider_id in seen:
                issues.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if not rider.orders and rider.state != IDLE:
                issues.append(f"rider #{rider.rider_id} has no orders but is not idle")
                if repair:
                    rider.reset_idle()
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order #{order.id} is queued on rider #{rider.rider_id} "
                        f"but records rider #{order.rider_id}"
                    )
                    if repair:
                        order.rider_id = rider.rider_id
            if not PathPlanner.is_on_road(rider.x, rider.y):
                issues.append(f"rider #{rider.rider_id} is off the road at ({rider.x}, {rider.y})")
                if repair:
                    rider.x, rider.y = PathPlanner.nearest_road_point(rider.x, rider.y)
                    rider.reset_idle()
        if not isinstance(self.funds, int):
            issues.append("funds is not an integer")
            if repair:
                set_value("funds", int(self.funds or 0))
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def export_state(self, path: Optional[str] = None) -> str:
        """Write the configuration, riders, orders and history to JSON.

        Args:
            path: Destination file. Defaults to the configured ``data_file``.

        Returns:
            The path that was written.
        """
        target = path or self.cfg["data_file"]
        data = {
            "config": dict(self.cfg),
            "system": {
                "funds": self.funds,
                "current_tick": self.current_tick,
                "rider_id_counter": self.rider_id_counter,
                "is_running": self.is_running,
            },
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
            "orders": [o.to_dict() for o in self.order_manager.order_list],
        }
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State exported to %s", target)
        return target


_system: Optional[SystemManager] = None


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise the global simulation system.

    Args:
        config_path: Optional JSON configuration file.

    Returns:
        The newly created :class:`SystemManager`.
    """
    global _system
    _system = SystemManager(config_path)
    return _system


def get_system() -> Optional[SystemManager]:
    """Return the system created by :func:`init_system`, if any."""
    return _system
