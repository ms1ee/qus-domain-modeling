"""System initialisation, rider recruitment and the main simulation tick.

``SystemManager`` owns the funds, the rider id counter, the running flag and
the simulated clock. Riders are stored in the global ``"riders"`` list.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from config import Configuration
from globalvar import _init, get_value, set_value
from grid import GridMap
from rider import Rider, STATE_IDLE

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Core manager for funds, riders and simulation state.

    Attributes:
        config: The active Configuration.
        funds: Current system funds (may be negative).
        rider_id_counter: Last assigned rider id.
        is_running: Controls the main loop.
        current_tick: Simulated time.
        recruitment_cost: Funds deducted per recruited rider.
        max_riders: Upper bound on rider count.
        grid_map: The shared map.
    """

    def __init__(self, config: Optional[Configuration] = None) -> None:
        """Create the manager with initial parameters from ``config``.

        Args:
            config: System parameters; defaults are used if omitted.
        """
        cfg = config or Configuration()
        self.config = cfg
        self.funds = cfg.initial_funds
        self.rider_id_counter = 0
        self.is_running = True
        self.current_tick = 0
        self.recruitment_cost = cfg.recruitment_cost
        self.max_riders = cfg.max_riders
        self.grid_map = GridMap()
        set_value("current_tick", 0)
        set_value("grid_map", self.grid_map)

    @property
    def riders(self) -> List[Rider]:
        """The live list of riders."""
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        return riders

    def recruit_rider(self, force: bool = False) -> Optional[Rider]:
        """Create a new rider and deduct the recruitment cost.

        Args:
            force: If True, ignore the funds and rider cap check (used when the
                system has no riders at all).

        Returns:
            The new Rider, or None if recruitment is not allowed.
        """
        if not force:
            if len(self.riders) >= self.max_riders:
                return None
            if self.funds < self.recruitment_cost:
                return None
        self.funds -= self.recruitment_cost
        self.rider_id_counter += 1
        rider = Rider(self.rider_id_counter)
        self.riders.append(rider)
        logger.info("Recruited rider %d (funds now %d)", rider.rider_id, self.funds)
        return rider

    def remove_rider(self, rider_id: int) -> bool:
        """Remove an idle rider with no assigned orders.

        Args:
            rider_id: Identifier of the rider to remove.

        Returns:
            True if the rider was removed.
        """
        for rider in self.riders:
            if rider.rider_id == rider_id:
                if rider.state != STATE_IDLE or rider.orders:
                    return False
                self.riders.remove(rider)
                logger.info("Removed rider %d", rider_id)
                return True
        return False

    def tick(self) -> List[Dict[str, Any]]:
        """Advance the simulation by one tick.

        Every rider moves once. Exceptions are caught per rider so that one
        faulty rider cannot stop the simulation; the rider is then recovered.

        Returns:
            Status records generated during this tick.
        """
        if not self.is_running:
            return []
        self.current_tick += 1
        set_value("current_tick", self.current_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path by design
                logger.exception("Error moving rider %d; recovering", rider.rider_id)
                rider.reset_after_error()
        self.check_consistency()
        return self._events_for_tick(self.current_tick)

    def _events_for_tick(self, tick: int) -> List[Dict[str, Any]]:
        """Collect log entries recorded at ``tick`` across all riders."""
        events: List[Dict[str, Any]] = []
        for rider in self.riders:
            for entry in reversed(rider.log):
                if entry["time"] < tick:
                    break
                if entry["time"] == tick:
                    events.append(entry)
        events.sort(key=lambda e: (e["rider_id"], e["time"]))
        return events

    def check_consistency(self) -> List[str]:
        """Verify rider/order state agreement and repair simple inconsistencies.

        Returns:
            Human-readable descriptions of the problems found and fixed.
        """
        problems: List[str] = []
        for rider in self.riders:
            before = len(rider.orders)
            rider.orders = [o for o in rider.orders if o.status != "completed"]
            if len(rider.orders) != before:
                problems.append(f"rider {rider.rider_id}: removed completed orders")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order {order.id} not bound to rider {rider.rider_id}; fixed"
                    )
                    order.rider_id = rider.rider_id
            if rider.state == STATE_IDLE and rider.orders and rider.orders[0].status != "assigned":
                problems.append(f"rider {rider.rider_id}: idle with active order; reset")
                rider.reset_after_error()
        for problem in problems:
            logger.warning("Consistency: %s", problem)
        return problems

    def stop(self) -> None:
        """Stop the main loop."""
        self.is_running = False

    def snapshot(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": self.rider_id_counter,
            "config": self.config.to_dict(),
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "order_ids": [o.id for o in r.orders],
                    "completed_order_ids": [o.id for o in r.completed_orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in (get_value("orders") or [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system snapshot to a JSON file.

        Args:
            path: Destination file path.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.snapshot(), handle, indent=2)
        logger.info("State saved to %s", path)


def init_system() -> SystemManager:
    """Initialise global state and create the system manager.

    Resets the global store, loads the configuration (defaults if no file),
    publishes the manager and grid under well-known keys, and starts with an
    empty rider list.

    Returns:
        The initialised SystemManager.
    """
    _init()
    config = Configuration.load_default()
    set_value("rider_speed", config.rider_speed)
    manager = SystemManager(config)
    set_value("system", manager)
    logger.info("System initialised with funds %d", manager.funds)
    return manager
