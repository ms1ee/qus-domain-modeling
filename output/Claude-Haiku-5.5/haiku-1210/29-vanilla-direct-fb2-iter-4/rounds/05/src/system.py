"""System initialisation, funds management, rider recruitment and ticks."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import _init, get_value, set_value
from order import OrderManager
from rider import STATE_IDLE, Rider

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "initial_funds": 1000,
    "recruit_cost": 300,
    "recruit_threshold": 300,
    "rider_speed": 10,
}


def init_system(config: Optional[Dict[str, Any]] = None) -> None:
    """Initialise global variables with the system's start-up parameters.

    Args:
        config: Optional overrides for ``DEFAULT_CONFIG``.
    """
    _init()
    merged = dict(DEFAULT_CONFIG)
    if config:
        merged.update(config)
    set_value("config", merged)
    set_value("funds", int(merged["initial_funds"]))
    set_value("riders", [])
    set_value("rider_id_counter", 0)
    set_value("running", True)
    set_value("tick", 0)
    set_value("pending_orders", [])
    set_value("all_orders", [])
    set_value("order_history", [])
    logger.info("System initialised with funds %s", merged["initial_funds"])


class SystemManager:
    """Manages funds, riders, recruitment, dispatching and simulated time."""

    def __init__(self) -> None:
        """Create the manager; ``init_system`` must have been called."""
        self.orders = OrderManager()

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    def _cfg(self, key: str) -> Any:
        """Return a configuration value with a fallback to defaults."""
        return (get_value("config") or {}).get(key, DEFAULT_CONFIG[key])

    @property
    def funds(self) -> int:
        """Current system fund balance (may be negative)."""
        return int(get_value("funds") or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider list."""
        return get_value("riders")

    @property
    def tick_count(self) -> int:
        """Current simulated time in ticks."""
        return int(get_value("tick") or 0)

    def idle_riders(self) -> List[Rider]:
        """Return riders that are idle and have no assigned orders."""
        return [r for r in self.riders
                if r.state == STATE_IDLE and not r.orders]

    # ------------------------------------------------------------------
    # Rider management
    # ------------------------------------------------------------------
    def create_rider(self) -> Rider:
        """Create a new rider with an auto-incremented ID and add it.

        Returns:
            The newly created rider.
        """
        counter = int(get_value("rider_id_counter") or 0) + 1
        set_value("rider_id_counter", counter)
        rider = Rider(counter, speed=int(self._cfg("rider_speed")))
        self.riders.append(rider)
        logger.info("Rider %s recruited", counter)
        return rider

    def recruit_if_needed(self) -> List[Rider]:
        """Recruit riders while pending orders exceed idle riders.

        Each recruit costs ``recruit_cost`` and requires funds of at least
        ``recruit_threshold``.

        Returns:
            Riders created by this call.
        """
        new_riders: List[Rider] = []
        pending = len(self.orders.pending_orders())
        threshold = int(self._cfg("recruit_threshold"))
        cost = int(self._cfg("recruit_cost"))
        while pending > len(self.idle_riders()) and self.funds >= threshold:
            self.funds = self.funds - cost
            new_riders.append(self.create_rider())
        return new_riders

    def dispatch(self) -> Tuple[List[Tuple[Any, Rider]], List[Rider]]:
        """Recruit if necessary and assign all pending orders.

        Returns:
            ``(assigned, new_riders)`` where ``assigned`` is a list of
            ``(order, rider)`` pairs and ``new_riders`` the recruits.
        """
        new_riders = self.recruit_if_needed()
        assigned = self.orders.dispatch_pending()
        return assigned, new_riders

    # ------------------------------------------------------------------
    # Simulated time
    # ------------------------------------------------------------------
    def tick(self) -> None:
        """Advance the simulation by one unit of time.

        Order: increment the clock, dispatch pending orders, move every
        rider, then verify state consistency.  Exceptions are logged so a
        single failure cannot stop the simulation.
        """
        if not get_value("running"):
            return
        set_value("tick", self.tick_count + 1)
        try:
            self.dispatch()
        except Exception:  # noqa: BLE001 - recovery path
            logger.exception("Dispatch failed during tick %s", self.tick_count)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # noqa: BLE001 - recovery path
                logger.exception("Rider %s failed to move", rider.rider_id)
        self.check_consistency()

    def check_consistency(self) -> int:
        """Repair inconsistent rider states.

        A rider that is not idle but has no orders is reset to idle.

        Returns:
            Number of repairs performed.
        """
        fixes = 0
        for rider in self.riders:
            if rider.state != STATE_IDLE and not rider.orders:
                logger.warning("Rider %s had no orders; resetting to idle",
                               rider.rider_id)
                rider.state = STATE_IDLE
                rider.path = []
                rider.target = None
                fixes += 1
        return fixes

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-serialisable view of the system state."""
        return {
            "tick": self.tick_count,
            "funds": self.funds,
            "riders": [
                {
                    "rider_id": r.rider_id,
                    "x": r.x,
                    "y": r.y,
                    "speed": r.speed,
                    "state": r.state,
                    "special_case": r.special_case,
                    "orders": [o.id for o in r.orders],
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in self.orders.all_orders()],
        }
