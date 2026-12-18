"""System initialization, funds, rider recruitment and simulation clock."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order import OrderManager
from order_model import Order
from path_planner import GridMap, PathPlanner
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"


@dataclass
class SystemConfig:
    """Tunable system parameters (loadable from a JSON file).

    Attributes:
        initial_funds: Starting system funds.
        recruitment_threshold: Minimum funds required to recruit a rider.
        recruitment_cost: Funds deducted per recruited rider.
        default_rider_speed: Speed of new riders (units/tick).
        default_rider_x: Spawn X coordinate of new riders.
        default_rider_y: Spawn Y coordinate of new riders.
    """

    initial_funds: int = 1000
    recruitment_threshold: int = 300
    recruitment_cost: int = 300
    default_rider_speed: int = 10
    default_rider_x: int = 435
    default_rider_y: int = 385

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SystemConfig":
        """Build a config from a dict, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        values = {k: int(v) for k, v in data.items() if k in known}
        return cls(**values)

    @classmethod
    def load(cls, path: Optional[str]) -> "SystemConfig":
        """Load configuration from a JSON file, falling back to defaults.

        Args:
            path: JSON file path; None or a missing file yields defaults.
        """
        if not path or not os.path.exists(path):
            logger.info("Config file %s not found; using defaults", path)
            return cls()
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return cls.from_dict(json.load(handle))
        except (OSError, ValueError, TypeError) as exc:
            logger.error("Failed to read config %s: %s; using defaults", path, exc)
            return cls()

    def to_dict(self) -> Dict[str, Any]:
        """Return the configuration as a plain dict."""
        return asdict(self)


class SystemManager:
    """Core manager for funds, riders, orders and the simulated clock.

    Attributes:
        config: Active SystemConfig.
        funds: Current system funds (may become negative only via external edits).
        rider_id_counter: Last issued rider id.
        is_running: Main-loop control flag.
        current_tick: Simulated time in ticks.
        grid: The 8x8 GridMap.
        planner: Shared PathPlanner used for route previews.
        order_manager: OrderManager owning all orders.
    """

    def __init__(self, config: Optional[SystemConfig] = None) -> None:
        self.config = config or SystemConfig()
        self.funds = int(self.config.initial_funds)
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.grid = GridMap()
        self.planner = PathPlanner(grid_size=self.grid.grid_dimension)
        self.order_manager = OrderManager()
        globalvar.set_value("riders", [])
        globalvar.set_value("current_tick", 0)

    @property
    def riders(self) -> List[Rider]:
        """The live rider list stored in the global variable store."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    def idle_riders(self) -> List[Rider]:
        """Riders with state idle and no assigned orders."""
        return [r for r in self.riders if r.state == STATE_IDLE and not r.orders]

    def create_rider(self) -> Optional[Rider]:
        """Recruit one rider if funds cover the recruitment cost.

        Returns:
            The new Rider, or None when funds are insufficient.
        """
        if self.funds < self.config.recruitment_cost:
            return None
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter,
                      self.config.default_rider_x,
                      self.config.default_rider_y,
                      self.config.default_rider_speed)
        self.funds -= self.config.recruitment_cost
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def try_recruit(self) -> int:
        """Recruit riders while funds >= threshold and pending orders exceed idle riders.

        Returns:
            Number of riders added.
        """
        added = 0
        pending = len(self.order_manager.pending_orders)
        while (self.funds >= self.config.recruitment_threshold
               and pending > len(self.idle_riders())):
            if self.create_rider() is None:
                break
            added += 1
        return added

    def _rider_by_id(self, rider_id: Optional[int]) -> Optional[Rider]:
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def submit_order(self, res_pos: Sequence[int], cus_pos: Sequence[int]
                     ) -> Tuple[Order, int, Optional[Rider]]:
        """Create an order, recruit if needed and try to assign it immediately.

        Returns:
            Tuple of (order, number_of_riders_added, assigned_rider_or_None).
        """
        order = self.order_manager.create_order(res_pos, cus_pos)
        added = self.try_recruit()
        self.order_manager.assign_pending()
        rider = self._rider_by_id(order.rider_id) if order.rider_id is not None else None
        return order, added, rider

    def active_orders(self) -> List[Order]:
        """Orders that are pending or currently carried by a rider."""
        active = list(self.order_manager.pending_orders)
        for rider in self.riders:
            active.extend(rider.orders)
        return active

    def has_active_orders(self) -> bool:
        """True when any order is still pending or in progress."""
        return bool(self.active_orders())

    def check_consistency(self) -> int:
        """Repair inconsistent rider states.

        Returns:
            Number of riders whose state was corrected.
        """
        fixes = 0
        for rider in self.riders:
            if not rider.orders and rider.state != STATE_IDLE:
                rider.state = STATE_IDLE
                rider.waypoints = []
                fixes += 1
        return fixes

    def tick(self) -> List[Order]:
        """Advance the simulation by one tick.

        Moves every rider, records completed deliveries, recruits if needed and
        assigns any pending orders that can now be served.

        Returns:
            Orders completed during this tick.
        """
        self.current_tick += 1
        globalvar.set_value("current_tick", self.current_tick)
        self.check_consistency()
        completed: List[Order] = []
        for rider in list(self.riders):
            try:
                done = rider.move()
            except Exception:  # error recovery: keep the simulation running
                logger.exception("Rider %d failed to move; resetting its route", rider.rider_id)
                rider.waypoints = []
                continue
            if done is not None:
                self.order_manager.record_completed(done)
                completed.append(done)
        self.try_recruit()
        self.order_manager.assign_pending()
        return completed

    def save_state(self, path: str = DEFAULT_STATE_PATH) -> str:
        """Persist configuration, riders and order history to a JSON file.

        Returns:
            The path written.
        """
        data = {
            "config": self.config.to_dict(),
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                    "log": r.log,
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.order_manager.all_orders],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialise global state and return a ready SystemManager.

    Args:
        config_path: Optional JSON configuration file path.

    Returns:
        The initialised SystemManager (funds 1000 unless configured otherwise).
    """
    globalvar._init()
    config = SystemConfig.load(config_path)
    return SystemManager(config)
