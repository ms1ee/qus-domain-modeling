"""System state management: funds, rider roster and the simulation clock."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import config
import globalvar
import order_model
from rider import STATE_IDLE, Rider, STATE_NAMES

logger = logging.getLogger(__name__)


def init_system() -> "SystemManager":
    """Initialise all global parameters and return the system manager.

    Resets the global store, sets funds from the configuration, creates an
    empty rider list, the rider id counter (0), the running flag (True), the
    simulated clock (0) and an empty order history.

    Returns:
        A :class:`SystemManager` bound to the global store.
    """
    globalvar._init()
    globalvar.set_value("funds", int(config.SETTINGS["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("running", True)
    globalvar.set_value("current_tick", 0)
    globalvar.set_value("orders", [])
    order_model.reset_order_ids()
    logger.info("system initialised with funds %d", config.SETTINGS["initial_funds"])
    return SystemManager()


def recruit_rider() -> Optional[Rider]:
    """Recruit a new idle rider if funds and capacity allow.

    Returns:
        The new :class:`Rider`, or None when the roster is full or funds are
        below the recruitment cost.
    """
    riders: List[Rider] = globalvar.get_value("riders", [])
    if len(riders) >= int(config.SETTINGS["max_riders"]):
        logger.warning("recruitment refused: rider capacity reached")
        return None

    funds = int(globalvar.get_value("funds", 0) or 0)
    cost = int(config.SETTINGS["recruitment_cost"])
    if funds < cost:
        logger.warning("recruitment refused: funds %d below cost %d", funds, cost)
        return None

    rider_id = int(globalvar.get_value("rider_id_counter", 0) or 0) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    globalvar.set_value("funds", funds - cost)
    rider = Rider(rider_id)
    riders.append(rider)
    logger.info("recruited rider %d", rider_id)
    return rider


class SystemManager:
    """Facade over the global system state."""

    @property
    def funds(self) -> int:
        """Current system funds (may be negative)."""
        return int(globalvar.get_value("funds", 0) or 0)

    @funds.setter
    def funds(self, value: int) -> None:
        globalvar.set_value("funds", int(value))

    @property
    def riders(self) -> List[Rider]:
        """The live rider roster."""
        return globalvar.get_value("riders", [])

    @property
    def current_tick(self) -> int:
        """Simulated time in ticks."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    @property
    def running(self) -> bool:
        """Whether the main loop should keep running."""
        return bool(globalvar.get_value("running", False))

    def stop(self) -> None:
        """Request that the main loop terminates."""
        globalvar.set_value("running", False)

    def recruit_rider(self) -> Optional[Rider]:
        """Recruit a rider. See :func:`recruit_rider`."""
        return recruit_rider()

    def find_rider(self, rider_id: int) -> Optional[Rider]:
        """Return the rider with ``rider_id`` or None."""
        for rider in self.riders:
            if rider.rider_id == rider_id:
                return rider
        return None

    def tick(self) -> int:
        """Advance the simulation by one tick.

        Every rider moves once. An exception raised by one rider is logged
        and that rider's route is rebuilt, so the other riders keep running.

        Returns:
            The new tick value.
        """
        new_tick = self.current_tick + 1
        globalvar.set_value("current_tick", new_tick)
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("error while moving rider %s", rider.rider_id)
                try:
                    rider.recover()
                except Exception:
                    logger.exception("recovery failed for rider %s", rider.rider_id)
        return new_tick

    def check_consistency(self) -> List[str]:
        """Check internal invariants and report any problems.

        Returns:
            Human-readable problem descriptions. An empty list means the
            state is consistent.
        """
        problems: List[str] = []
        seen: set = set()
        size = config.MAP_SIZE
        for rider in self.riders:
            if rider.rider_id in seen:
                problems.append(f"duplicate rider id {rider.rider_id}")
            seen.add(rider.rider_id)
            if rider.state not in STATE_NAMES:
                problems.append(f"rider {rider.rider_id} has invalid state {rider.state}")
            if rider.state == STATE_IDLE and rider.orders:
                problems.append(
                    f"rider {rider.rider_id} is idle but holds {len(rider.orders)} order(s)"
                )
            if rider.state != STATE_IDLE and not rider.orders:
                problems.append(
                    f"rider {rider.rider_id} is {rider.state_name} without orders"
                )
            for order in rider.orders:
                if order.status == "completed":
                    problems.append(
                        f"completed order {order.id} still assigned to rider {rider.rider_id}"
                    )
            if not (0 <= rider.x <= size and 0 <= rider.y <= size):
                problems.append(f"rider {rider.rider_id} is outside the map")
        return problems

    def to_dict(self) -> Dict[str, Any]:
        """Return the full system state as a JSON-serialisable dictionary."""
        return {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": int(globalvar.get_value("rider_id_counter", 0) or 0),
            "settings": dict(config.SETTINGS),
            "riders": [rider.to_dict() for rider in self.riders],
            "orders": [order.to_dict() for order in globalvar.get_value("orders", [])],
        }

    def save_state(self, path: str) -> str:
        """Write the system state to a JSON file.

        Args:
            path: Destination file path.

        Returns:
            The path that was written.

        Raises:
            OSError: If the file cannot be written.
        """
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
        logger.info("state saved to %s", path)
        return path
