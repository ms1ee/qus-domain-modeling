"""Core system manager: funds, rider recruitment, ticks and persistence."""

import json
import logging
from typing import Any, Dict, List, Optional, Sequence

import config
import globalvar
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns the global simulation state and drives each tick."""

    def __init__(self) -> None:
        """Create the manager and its order manager."""
        self.order_manager = OrderManager()

    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("funds", 0) or 0)

    @property
    def current_tick(self) -> int:
        """Current simulated time."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def is_running(self) -> bool:
        """Return True while the main loop should keep running."""
        return bool(globalvar.get_value("running_state", False))

    def get_riders(self) -> List[Rider]:
        """Return the list of riders."""
        return globalvar.get_value("riders", [])

    def recruit_rider(self) -> Rider:
        """Create a new idle rider and pay the hiring cost.

        Returns:
            The newly recruited rider.
        """
        counter = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
        globalvar.set_value("rider_id_counter", counter)
        rider = Rider(counter)
        self.get_riders().append(rider)
        cost = int(globalvar.get_value("rider_hire_cost", 0) or 0)
        globalvar.set_value("funds", self.funds - cost)
        logger.info("Recruited rider %d", rider.rider_id)
        return rider

    def check_recruitment(self) -> Optional[Rider]:
        """Recruit a rider automatically if funds reach the threshold.

        Returns:
            The new rider if one was created, otherwise None.
        """
        threshold = int(globalvar.get_value("recruit_threshold", 300) or 0)
        if self.funds >= threshold:
            return self.recruit_rider()
        return None

    def check_consistency(self) -> None:
        """Repair rider state inconsistencies (state vs. order list)."""
        for rider in self.get_riders():
            if not rider.orders and rider.state != STATE_IDLE:
                logger.warning("Repairing rider %d state", rider.rider_id)
                rider.state = STATE_IDLE
                rider.route = []
                rider.target = None
                rider.special_case = False

    def tick(self) -> None:
        """Advance the whole simulation by one unit of time.

        Each rider moves once, queued orders are retried, recruitment is
        checked and state consistency is verified. Exceptions raised by a
        single rider are logged and do not stop the other riders.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        for rider in list(self.get_riders()):
            try:
                rider.move()
            except Exception:  # error recovery: isolate faulty rider
                logger.exception("Rider %d failed during tick; resetting", rider.rider_id)
                rider.orders = []
                rider.state = STATE_IDLE
                rider.route = []
                rider.target = None
        self.order_manager.retry_pending()
        self.check_recruitment()
        self.check_consistency()

    def place_order(self, restaurant_pos: Sequence[int], customer_pos: Sequence[int]) -> Dict[str, Any]:
        """Create an order from user input and dispatch it.

        Args:
            restaurant_pos: Restaurant ``(x, y)`` coordinates.
            customer_pos: Customer ``(x, y)`` coordinates.

        Returns:
            A dictionary with keys ``order``, ``rider`` (assigned rider or
            None), and ``new_rider`` (recruited rider or None).
        """
        new_rider = self.check_recruitment()
        order = self.order_manager.create_order(restaurant_pos, customer_pos)
        rider = self.order_manager.dispatch(order)
        return {"order": order, "rider": rider, "new_rider": new_rider}

    def stop(self) -> None:
        """Signal the main loop to terminate."""
        globalvar.set_value("running_state", False)

    def shutdown(self, path: Optional[str] = None) -> None:
        """Stop the system and persist its state."""
        self.stop()
        try:
            self.save_state(path or config.STATE_FILE)
        except OSError as exc:
            logger.error("Could not save state: %s", exc)

    def to_state_dict(self) -> Dict[str, Any]:
        """Build a JSON-serializable snapshot of the system."""
        return {
            "funds": self.funds,
            "current_tick": self.current_tick,
            "rider_id_counter": globalvar.get_value("rider_id_counter", 0),
            "parameters": {key: globalvar.get_value(key) for key in config.DEFAULT_CONFIG},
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
                for r in self.get_riders()
            ],
            "orders": [o.to_dict() for o in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: str) -> None:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_state_dict(), handle, indent=2)


def init_system(config_path: Optional[str] = None) -> SystemManager:
    """Initialize global variables, configuration and the system manager.

    Args:
        config_path: Optional path to a JSON configuration file.

    Returns:
        The initialized SystemManager. Riders are recruited automatically
        when the initial funds reach the recruitment threshold.
    """
    globalvar._init()
    params = config.load_config(config_path)
    for key, value in params.items():
        globalvar.set_value(key, value)
    globalvar.set_value("funds", params["initial_funds"])
    manager = SystemManager()
    globalvar.set_value("system_manager", manager)
    manager.check_recruitment()
    logger.info("System initialized with funds=%d", manager.funds)
    return manager
