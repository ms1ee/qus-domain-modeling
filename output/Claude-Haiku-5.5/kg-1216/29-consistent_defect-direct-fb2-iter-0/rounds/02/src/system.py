"""System-level resource management: funds, rider recruitment and the clock."""

import json
import logging
import os
from typing import Any, Callable, Dict, List, Optional

import globalvar
from order_model import Order
from rider import IDLE, Rider

logger = logging.getLogger("dispatch.system")

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_min_funds": 300,
    "recruit_cost": 500,
    "rider_speed": 10,
    "spawn_position": [400, 400],
}


class SystemManager:
    """Manages funds, the rider roster, recruitment and simulated time."""

    def __init__(self) -> None:
        """Bind the manager to the active configuration."""
        self.config: Dict[str, Any] = globalvar.get_value("config") or dict(DEFAULT_CONFIG)

    # ----------------------------------------------------------- properties
    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(globalvar.get_value("system_funds", 0))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("system_running", True))

    @property
    def tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0))

    def stop(self) -> None:
        """Signal the main loop to exit."""
        globalvar.set_value("system_running", False)

    # ------------------------------------------------------------ queries
    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and have no pending assignment."""
        return [r for r in self.riders if r.state == IDLE and not r.assigned_orders()]

    def pending_orders(self) -> List[Order]:
        """Return orders that have not yet been assigned to a rider."""
        return [o for o in (globalvar.get_value("orders") or []) if o.status == "created"]

    # --------------------------------------------------------- recruitment
    def should_recruit(self) -> bool:
        """Return True when a new rider should be recruited.

        Recruitment requires funds of at least the configured minimum and more
        pending orders than idle riders.
        """
        pending = len(self.pending_orders())
        idle = len(self.idle_riders())
        return self.funds >= int(self.config["recruit_min_funds"]) and pending > idle

    def recruit_rider(self) -> Rider:
        """Create a new rider (auto-registered), deduct the recruitment cost.

        Returns:
            The newly created Rider.
        """
        rider_id = globalvar.next_counter("rider_id_counter")
        spawn_x, spawn_y = self.config["spawn_position"]
        rider = Rider(rider_id, int(spawn_x), int(spawn_y), int(self.config["rider_speed"]))
        globalvar.set_value("system_funds", self.funds - int(self.config["recruit_cost"]))
        logger.info("Recruited rider %s; funds now %s", rider_id, self.funds)
        return rider

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider if the recruitment condition holds.

        Returns:
            The new Rider, or None if no recruitment happened.
        """
        if self.should_recruit():
            return self.recruit_rider()
        return None

    # ----------------------------------------------------------- simulation
    def advance_tick(self) -> int:
        """Advance the simulated clock by one tick and move every rider.

        Exceptions raised by a rider are logged and the rider is recovered so
        that the rest of the simulation continues.

        Returns:
            The new tick value.
        """
        globalvar.set_value("current_tick", self.tick + 1)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery must not stop the loop
                logger.exception("Error while moving rider %s", rider.rider_id)
                rider.reset_after_error()
        return self.tick

    def run_until(self, predicate: Callable[[], bool], max_ticks: int = 2000) -> int:
        """Advance ticks until ``predicate`` returns True.

        Args:
            predicate: Condition checked before each tick.
            max_ticks: Safety limit on the number of ticks.

        Returns:
            Number of ticks executed.
        """
        executed = 0
        while not predicate() and executed < max_ticks:
            self.advance_tick()
            executed += 1
        return executed

    # ---------------------------------------------------------- consistency
    def check_consistency(self) -> List[str]:
        """Verify internal invariants and return a list of problems found.

        Returns:
            Human-readable problem descriptions; empty when consistent.
        """
        problems: List[str] = []
        riders = {r.rider_id: r for r in self.riders}
        if len(riders) != len(self.riders):
            problems.append("Duplicate rider ids detected.")
        for order in globalvar.get_value("orders") or []:
            if order.status in ("assigned", "picking_up", "delivering"):
                rider = riders.get(order.rider_id)
                if rider is None or order not in rider.orders:
                    problems.append(f"Order {order.id} is not registered with its rider.")
        for rider in self.riders:
            if rider.state == IDLE and rider.current_order is not None:
                problems.append(f"Rider {rider.rider_id} is idle but holds an order.")
            if rider.state != IDLE and rider.current_order is None:
                problems.append(f"Rider {rider.rider_id} is busy without an order.")
        return problems

    # ------------------------------------------------------- persistence
    def export_state(self, path: str) -> None:
        """Write configuration, riders and orders to a JSON file.

        Args:
            path: Destination file path.
        """
        data = {
            "config": self.config,
            "system_funds": self.funds,
            "current_tick": self.tick,
            "riders": [r.to_dict() for r in self.riders],
            "orders": [o.to_dict() for o in (globalvar.get_value("orders") or [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State exported to %s", path)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global state and return the system manager.

    Args:
        config_path: Optional JSON file overriding default parameters.

    Returns:
        A ready-to-use SystemManager.
    """
    globalvar._init()
    config: Dict[str, Any] = dict(DEFAULT_CONFIG)
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                config.update(loaded)
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read config %s: %s", config_path, exc)
    globalvar.set_value("config", config)
    globalvar.set_value("system_funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("system_running", True)
    globalvar.set_value("current_tick", 0)
    return SystemManager()
