"""System manager: funds, rider pool, simulation clock and order dispatch."""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Sequence

import globalvar
from config import DEFAULT_CONFIG, load_config
from order import OrderManager, find_best_rider_for_order
from order_model import parse_order_coordinates
from path_planner import GridMap, PathPlanner
from rider import IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Core coordinator for funds, riders, time and order dispatch.

    Attributes:
        funds: System balance (integer, may become negative).
        rider_id_counter: Last issued rider id.
        is_running: Controls the main loop.
        current_tick: Simulated time.
        recruitment_cost: Cost deducted for each recruited rider.
        max_riders: Upper bound on the rider pool.
        delivery_fee: Income credited per completed delivery.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        """Initialise global state and system parameters.

        Args:
            config: Optional overrides for DEFAULT_CONFIG keys.
        """
        cfg: Dict[str, Any] = dict(DEFAULT_CONFIG)
        cfg.update(config or {})
        globalvar._init()
        self.config = cfg
        self.funds: int = int(cfg["initial_funds"])
        self.rider_id_counter: int = 0
        self.is_running: bool = True
        self.current_tick: int = 0
        self.recruitment_cost: int = int(cfg["recruitment_cost"])
        self.max_riders: int = int(cfg["max_riders"])
        self.delivery_fee: int = int(cfg["delivery_fee"])
        self.grid = GridMap()
        self.planner = PathPlanner(self.grid)
        self.order_manager = OrderManager()
        globalvar.set_value("riders", [])
        globalvar.set_value("current_tick", 0)
        logger.info("System initialised with funds=%d", self.funds)

    @property
    def riders(self) -> List[Rider]:
        """The live rider list (shared through globalvar)."""
        return globalvar.get_value("riders", [])

    # ------------------------------------------------------------ rider pool
    def recruit_rider(self) -> Optional[Rider]:
        """Create a new rider if funds and the pool cap allow it.

        Returns:
            The new Rider, or None if recruitment is not possible.
        """
        if len(self.riders) >= self.max_riders:
            return None
        if self.funds < self.recruitment_cost:
            return None
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        self.funds -= self.recruitment_cost
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def ensure_capacity(self) -> bool:
        """Recruit a rider when every existing rider is already busy.

        Returns:
            True if a new rider was added.
        """
        if any(not rider.orders for rider in self.riders):
            return False
        return self.recruit_rider() is not None

    # ------------------------------------------------------------- dispatch
    def submit_order(self, values: Sequence[int]) -> Dict[str, Any]:
        """Create an order from raw coordinates and assign it to a rider.

        Args:
            values: ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

        Returns:
            A dictionary with keys: order_id, restaurant, customer, new_rider,
            rider_id, speed, route (list of points starting at the rider's
            position), distance, estimated_ticks.

        Raises:
            ValueError: If the coordinates are invalid.
            RuntimeError: If no rider can be assigned.
        """
        if not self.is_running:
            raise RuntimeError("the system has been shut down")
        rx, ry, cx, cy = parse_order_coordinates(values)
        added = self.ensure_capacity()
        order = self.order_manager.create_order((rx, ry, cx, cy))
        rider = find_best_rider_for_order(order)
        if rider is None:
            self.order_manager.discard(order)
            raise RuntimeError(
                "no rider is available and funds are insufficient to recruit one"
            )
        order.assign_to(rider.rider_id)
        route = self.planner.plan_route(
            rider.position(), order.restaurant, order.customer, rider.speed
        )
        logger.info("Order %d dispatched to rider %d", order.id, rider.rider_id)
        return {
            "order_id": order.id,
            "restaurant": order.restaurant,
            "customer": order.customer,
            "new_rider": added,
            "rider_id": rider.rider_id,
            "speed": rider.speed,
            "route": [rider.position()] + route.path,
            "distance": route.total_distance,
            "estimated_ticks": route.estimated_ticks,
        }

    # ---------------------------------------------------------- simulation
    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves once; completed deliveries credit the delivery fee
        and update order statistics. Exceptions in a rider's update are logged
        and the rider is reset to idle so the simulation keeps running.

        Returns:
            The new current tick.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Rider %d failed; resetting to idle", rider.rider_id)
                rider.reset_to_idle()
        for rider in self.riders:
            for order in rider.pop_finished():
                self.funds += self.delivery_fee
                self.order_manager.handle_completed(order)
        self.check_consistency()
        return self.current_tick

    def run_ticks(self, steps: int) -> int:
        """Advance the simulation by ``steps`` ticks and return the tick."""
        for _ in range(steps):
            self.tick()
        return self.current_tick

    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistent rider/order state.

        Returns:
            Human-readable descriptions of the problems found (empty if none).
        """
        issues: List[str] = []
        for rider in self.riders:
            if rider.state != IDLE and not rider.orders:
                issues.append(f"rider {rider.rider_id} busy without orders; reset")
                rider.reset_to_idle()
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    issues.append(
                        f"order {order.id} owner mismatch on rider {rider.rider_id}; fixed"
                    )
                    order.rider_id = rider.rider_id
        for issue in issues:
            logger.warning("Consistency check: %s", issue)
        return issues

    def shutdown(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    # ---------------------------------------------------------- persistence
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the whole system."""
        return {
            "config": dict(self.config),
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "current_tick": self.current_tick,
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in self.order_manager.orders],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to ``path`` as JSON (atomic replace).

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2, default=str)
        os.replace(tmp_path, path)
        logger.info("State saved to %s", path)


def init_system(config: Any = None) -> SystemManager:
    """Create and initialise the system.

    Accepts no argument, a dict of parameter overrides, or a path to a JSON
    configuration file. On startup the system automatically recruits its
    first rider when the funds allow it, so the rider list is not empty
    after initialisation.

    Args:
        config: ``None``, a dict of overrides, or a config file path.

    Returns:
        A ready-to-use SystemManager.
    """
    system = SystemManager(load_config(config))
    system.recruit_rider()
    return system
