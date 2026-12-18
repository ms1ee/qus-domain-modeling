"""System-level state management: funds, riders, ticks, and persistence."""

import json
import logging

import config
import globalvar
from globalvar import get_value, set_value
from path_planner import PathPlanner
from rider import Rider, STATE_NAMES  # noqa: F401

logger = logging.getLogger(__name__)


class SystemManager:
    """Owns the global simulation state.

    The values are kept in :mod:`globalvar` so that other modules can read them
    without circular imports. Properties provide typed access.
    """

    def __init__(self):
        """Initialise funds, rider list, counters, and the running flag."""
        set_value("funds", int(config.INITIAL_FUNDS))
        set_value("riders", [])
        set_value("riderIdCounter", 0)
        set_value("isRunning", True)
        set_value("currentTick", 0)
        set_value("recruitmentCost", int(config.RECRUITMENT_COST))
        set_value("orders", [])
        set_value("nextOrderId", 1)
        logger.info("System initialised with funds %d", config.INITIAL_FUNDS)

    @property
    def funds(self):
        """Current fund balance (may be negative)."""
        return int(get_value("funds", 0))

    @funds.setter
    def funds(self, value):
        set_value("funds", int(value))

    @property
    def riders(self):
        """The list of all riders."""
        return get_value("riders", [])

    @property
    def rider_id_counter(self):
        """The last rider id issued."""
        return int(get_value("riderIdCounter", 0))

    @rider_id_counter.setter
    def rider_id_counter(self, value):
        set_value("riderIdCounter", int(value))

    @property
    def current_tick(self):
        """The current simulated time."""
        return int(get_value("currentTick", 0))

    @current_tick.setter
    def current_tick(self, value):
        set_value("currentTick", int(value))

    @property
    def is_running(self):
        """True while the main loop should keep running."""
        return bool(get_value("isRunning", False))

    @property
    def recruitment_cost(self):
        """Cost deducted from funds for each new rider."""
        return int(get_value("recruitmentCost", config.RECRUITMENT_COST))

    def stop(self):
        """Request the main loop to terminate."""
        set_value("isRunning", False)

    def recruit_rider(self):
        """Create a new rider if funds and capacity allow.

        Returns:
            Rider | None: The new rider, or None when the rider limit is
            reached or funds are insufficient.
        """
        if len(self.riders) >= config.MAX_RIDERS:
            logger.info("Recruitment skipped: rider limit %d reached", config.MAX_RIDERS)
            return None
        cost = self.recruitment_cost
        if self.funds < cost:
            logger.info("Recruitment skipped: funds %d below cost %d", self.funds, cost)
            return None
        self.rider_id_counter = self.rider_id_counter + 1
        rider = Rider(self.rider_id_counter)
        self.funds = self.funds - cost
        self.riders.append(rider)
        logger.info("Recruited rider #%d for %d (funds now %d)",
                    rider.rider_id, cost, self.funds)
        return rider

    def advance_tick(self):
        """Advance the simulation by one tick and move every rider.

        A failing rider is recovered individually so the other riders keep
        operating.

        Returns:
            list[dict]: Status-change entries produced during this tick.
        """
        self.current_tick = self.current_tick + 1
        riders = list(self.riders)
        marks = {r.rider_id: len(r.log) for r in riders}
        for rider in riders:
            try:
                rider.move()
            except Exception:  # pylint: disable=broad-except
                logger.exception("Error moving rider #%d; recovering", rider.rider_id)
                try:
                    rider.recover()
                except Exception:  # pylint: disable=broad-except
                    logger.exception("Recovery failed for rider #%d", rider.rider_id)
                    rider.state = config.STATE_IDLE
                    rider.route = []
        events = []
        for rider in riders:
            events.extend(rider.log[marks[rider.rider_id]:])
        events.sort(key=lambda e: (e["tick"], e["rider_id"]))
        return events

    def check_consistency(self):
        """Verify internal invariants.

        Returns:
            list[str]: Human-readable problems; empty when the state is valid.
        """
        problems = []
        ids = [r.rider_id for r in self.riders]
        if len(set(ids)) != len(ids):
            problems.append("duplicate rider identifiers detected")
        if ids and max(ids) > self.rider_id_counter:
            problems.append("rider id counter is behind issued rider ids")
        if len(self.riders) > config.MAX_RIDERS:
            problems.append("rider count exceeds configured maximum")
        for rider in self.riders:
            if rider.state not in STATE_NAMES:
                problems.append(f"rider #{rider.rider_id} has invalid state {rider.state}")
            if rider.state == config.STATE_IDLE and rider.route:
                problems.append(f"idle rider #{rider.rider_id} still has a route")
            if not PathPlanner.is_road(rider.x, rider.y):
                problems.append(f"rider #{rider.rider_id} is off the road network")
            for order in rider.orders:
                if order.rider_id != rider.rider_id:
                    problems.append(
                        f"order #{order.id} is listed by rider #{rider.rider_id} "
                        f"but assigned to #{order.rider_id}")
                if order.status == "completed":
                    problems.append(f"completed order #{order.id} still queued on rider #{rider.rider_id}")
        return problems

    def save_state(self, path=None):
        """Persist the current state to a JSON file.

        Args:
            path: Destination file; defaults to ``config.STATE_FILE``.

        Returns:
            str: The path that was written.
        """
        path = path or config.STATE_FILE
        data = {
            "tick": self.current_tick,
            "funds": self.funds,
            "rider_id_counter": self.rider_id_counter,
            "system_parameters": {
                "recruitment_cost": self.recruitment_cost,
                "delivery_fee": config.DELIVERY_FEE,
                "max_riders": config.MAX_RIDERS,
                "max_orders_per_rider": config.MAX_ORDERS_PER_RIDER,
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
                }
                for r in self.riders
            ],
            "orders": [o.to_dict() for o in get_value("orders", [])],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        logger.info("State saved to %s", path)
        return path


def init_system():
    """Reset global state and create the system manager.

    Returns:
        SystemManager: The initialised manager, also stored under the key
        ``"system"`` in :mod:`globalvar`.
    """
    globalvar._init()  # pylint: disable=protected-access
    manager = SystemManager()
    set_value("system", manager)
    return manager
