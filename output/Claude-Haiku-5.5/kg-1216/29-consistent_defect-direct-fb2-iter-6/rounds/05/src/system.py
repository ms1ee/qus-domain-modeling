"""System-level management: funds, riders, simulated time and recovery."""

from __future__ import annotations

import logging
from typing import Any

import globalvar
import persistence
from rider import DELIVERING, IDLE, PICKING_UP, Rider

logger = logging.getLogger("dispatch.system")

MAP_LIMIT = 800


class SystemManager:
    """Manages system funds, rider recruitment, the tick loop and consistency.

    The class reads its parameters from the ``config`` global set by
    ``init_system()``.
    """

    def __init__(self) -> None:
        """Create a manager bound to the current global state."""
        config = globalvar.get_value("config") or {}
        self.threshold = int(config.get("recruit_funds_threshold", 300))
        self.recruit_cost = int(config.get("recruit_cost", 500))

    # ----------------------------------------------------------- properties
    @property
    def funds(self) -> int:
        """Current system fund balance."""
        return int(globalvar.get_value("system_funds") or 0)

    @property
    def riders(self) -> list[Rider]:
        """List of all riders in the system."""
        return globalvar.get_value("riders")

    @property
    def is_running(self) -> bool:
        """Main-loop control flag."""
        return bool(globalvar.get_value("system_running"))

    @property
    def current_tick(self) -> int:
        """Simulated time in ticks."""
        return int(globalvar.get_value("current_tick") or 0)

    # -------------------------------------------------------------- control
    def stop(self) -> None:
        """Request the main loop to exit."""
        globalvar.set_value("system_running", False)
        logger.info("System stop requested")

    def adjust_funds(self, delta: int) -> None:
        """Add ``delta`` (may be negative) to the fund balance.

        Args:
            delta: Amount to add.
        """
        globalvar.set_value("system_funds", self.funds + int(delta))

    def idle_riders(self) -> list[Rider]:
        """Riders with no active orders."""
        return [r for r in self.riders if r.is_idle()]

    # ------------------------------------------------------------ recruitment
    def recruit_rider(self) -> Rider:
        """Create a new rider, charge the recruitment cost and register it.

        Returns:
            The newly created ``Rider``.
        """
        new_id = int(globalvar.get_value("rider_id_counter") or 0) + 1
        globalvar.set_value("rider_id_counter", new_id)
        rider = Rider(new_id)
        self.riders.append(rider)
        self.adjust_funds(-self.recruit_cost)
        logger.info("Recruited rider %s (cost %s)", new_id, self.recruit_cost)
        return rider

    def maybe_recruit(self, pending_orders: int) -> Rider | None:
        """Recruit a rider if funds allow and demand exceeds idle capacity.

        Args:
            pending_orders: Number of pending (active) orders, including the
                order being processed.

        Returns:
            The new rider, or None if no recruitment happened.
        """
        if self.funds >= self.threshold and pending_orders > len(self.idle_riders()):
            return self.recruit_rider()
        return None

    # --------------------------------------------------------------- ticking
    def _resolve_conflicts(self) -> None:
        """Make the lower-priority rider yield when two riders share a point.

        The rider with the smaller ID keeps moving; the other sets its
        ``special_case`` flag and waits one tick, which prevents deadlock.
        """
        occupied: dict[tuple[int, int], int] = {}
        for rider in sorted(self.riders, key=lambda r: r.rider_id):
            rider.special_case = False
            if rider.is_idle():
                continue
            position = (rider.x, rider.y)
            if position in occupied:
                rider.special_case = True
                logger.debug(
                    "Rider %s yields at %s to rider %s",
                    rider.rider_id,
                    position,
                    occupied[position],
                )
            else:
                occupied[position] = rider.rider_id

    def tick(self) -> None:
        """Advance the simulation by one tick.

        Increments simulated time, resolves path conflicts and moves every
        rider. Consistency checks run every 100 ticks.
        """
        globalvar.set_value("current_tick", self.current_tick + 1)
        self._resolve_conflicts()
        for rider in list(self.riders):
            try:
                rider.move()
            except Exception:  # pragma: no cover - defensive recovery
                logger.exception("Rider %s failed to move; resetting", rider.rider_id)
                rider.state = IDLE
        if self.current_tick % 100 == 0:
            for issue in self.check_consistency():
                logger.warning("Consistency fix: %s", issue)

    # ----------------------------------------------------------- consistency
    def check_consistency(self) -> list[str]:
        """Verify and repair internal state.

        Returns:
            Human-readable descriptions of every repair performed.
        """
        issues: list[str] = []
        if not isinstance(globalvar.get_value("system_funds"), int):
            globalvar.set_value("system_funds", self.funds)
            issues.append("system funds coerced to integer")

        seen_ids: set[int] = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append(f"duplicate rider id {rider.rider_id} detected")
            seen_ids.add(rider.rider_id)
            has_active = not rider.is_idle()
            if has_active and rider.state == IDLE:
                rider.state = PICKING_UP
                issues.append(f"rider {rider.rider_id} had orders but was idle")
            elif not has_active and rider.state != IDLE:
                rider.state = IDLE
                issues.append(f"rider {rider.rider_id} had no orders but was busy")
            if not (0 <= rider.x <= MAP_LIMIT and 0 <= rider.y <= MAP_LIMIT):
                rider.x = min(max(rider.x, 0), MAP_LIMIT)
                rider.y = min(max(rider.y, 0), MAP_LIMIT)
                issues.append(f"rider {rider.rider_id} position clamped to map")

        max_id = max(seen_ids, default=0)
        if int(globalvar.get_value("rider_id_counter") or 0) < max_id:
            globalvar.set_value("rider_id_counter", max_id)
            issues.append("rider id counter resynchronised")
        return issues


def init_system() -> SystemManager:
    """Initialise global state, load configuration and return a manager.

    Sets system funds to 1000, an empty rider list, rider ID counter 0,
    the running flag to True and simulated time to 0 (plus order storage).

    Returns:
        A ``SystemManager`` bound to the initialised state.
    """
    config = persistence.load_config()
    globalvar._init()
    globalvar.set_value("config", config)
    globalvar.set_value("system_funds", int(config["initial_funds"]))
    globalvar.set_value("riders", [])
    globalvar.set_value("rider_id_counter", 0)
    globalvar.set_value("orders", [])
    globalvar.set_value("order_id_counter", 0)
    globalvar.set_value("system_running", True)
    globalvar.set_value("current_tick", 0)

    level_name = str(config.get("log_level", "WARNING")).upper()
    level = getattr(logging, level_name, logging.WARNING)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("System initialised with funds %s", config["initial_funds"])
    return SystemManager()
