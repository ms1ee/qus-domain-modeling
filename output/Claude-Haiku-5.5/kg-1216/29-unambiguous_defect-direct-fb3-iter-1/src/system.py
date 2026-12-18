"""System-level resource management: funds, rider roster and simulation clock."""

import logging

import globalvar
import settings
from rider import Rider, STATE_IDLE
from order_model import ORDER_COMPLETED, ORDER_PICKING_UP, ORDER_DELIVERING

logger = logging.getLogger("dispatch.system")


class SystemManager:
    """Manages funds, the rider roster, recruitment and the simulation tick.

    All state is held in the ``globalvar`` store so every module sees the
    same funds, rider list and clock.
    """

    @property
    def funds(self):
        """int: current system fund balance (may be negative)."""
        return globalvar.get_value("funds", 0)

    @property
    def riders(self):
        """list[Rider]: the dynamic rider roster."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        return riders

    @property
    def tick_count(self):
        """int: number of ticks simulated so far."""
        return globalvar.get_value("tick", 0)

    @property
    def running(self):
        """bool: whether the main loop should keep running."""
        return bool(globalvar.get_value("running", True))

    def stop(self):
        """Signal the main loop to exit."""
        globalvar.set_value("running", False)

    def adjust_funds(self, delta):
        """Add ``delta`` (possibly negative) to the fund balance.

        Args:
            delta: integer amount to add.

        Returns:
            int: the new balance.
        """
        new_value = self.funds + int(delta)
        globalvar.set_value("funds", new_value)
        return new_value

    def idle_riders(self):
        """Return the riders whose state is idle.

        Returns:
            list[Rider]
        """
        return [r for r in self.riders if r.state == STATE_IDLE]

    def can_recruit(self):
        """Report whether a new rider may be recruited now.

        Returns:
            bool: True when funds cover the recruit cost and the roster is
            below ``MAX_RIDERS``.
        """
        return self.funds >= settings.RECRUIT_COST and len(self.riders) < settings.MAX_RIDERS

    def recruit_rider(self):
        """Recruit a new rider if funds and capacity allow.

        The Rider constructor registers the new rider in the roster.

        Returns:
            Rider or None: the new rider, or None when recruitment is not possible.
        """
        if not self.can_recruit():
            logger.warning("Recruitment refused: funds=%s riders=%d", self.funds, len(self.riders))
            return None
        rider_id = globalvar.get_value("rider_id_counter", 0) + 1
        globalvar.set_value("rider_id_counter", rider_id)
        rider = Rider(rider_id)
        self.adjust_funds(-settings.RECRUIT_COST)
        if rider not in self.riders:
            self.riders.append(rider)
        logger.info("Recruited rider #%d at (%d,%d)", rider.rider_id, rider.x, rider.y)
        return rider

    def tick(self, count=1):
        """Advance the simulated clock and move every rider.

        Args:
            count: number of ticks to simulate.
        """
        for _ in range(int(count)):
            globalvar.set_value("tick", self.tick_count + 1)
            for rider in list(self.riders):
                rider.move()

    def check_consistency(self):
        """Check the rider roster and order records for inconsistencies.

        Returns:
            list[str]: human-readable descriptions of each problem found.
        """
        issues = []
        seen_ids = set()
        for rider in self.riders:
            if rider.rider_id in seen_ids:
                issues.append("duplicate rider id %d" % rider.rider_id)
            seen_ids.add(rider.rider_id)
            if (rider.state != STATE_IDLE) != bool(rider.stops):
                issues.append(
                    "rider #%d state %d inconsistent with %d pending stops"
                    % (rider.rider_id, rider.state, len(rider.stops))
                )
            for order in rider.orders:
                if order.status == ORDER_COMPLETED:
                    issues.append("rider #%d still holds completed order %d" % (rider.rider_id, order.id))
                if order.rider_id is not None and order.rider_id != rider.rider_id:
                    issues.append(
                        "order %d held by rider #%d but assigned to %s"
                        % (order.id, rider.rider_id, order.rider_id)
                    )
        holders = set()
        for rider in self.riders:
            for order in rider.orders:
                holders.add(order.id)
        for order in globalvar.get_value("orders") or []:
            if order.status in (ORDER_PICKING_UP, ORDER_DELIVERING) and order.id not in holders:
                issues.append("order %d is active but held by no rider" % order.id)
        for issue in issues:
            logger.warning("Consistency issue: %s", issue)
        return issues

    def recover(self):
        """Repair recoverable inconsistencies in the rider roster.

        Completed orders are removed from rider lists, stale stops are dropped
        and rider states are re-derived from the remaining stops.

        Returns:
            list[str]: descriptions of the repairs performed.
        """
        actions = []
        for rider in self.riders:
            kept_orders = [o for o in rider.orders if o.status != ORDER_COMPLETED]
            if len(kept_orders) != len(rider.orders):
                actions.append("removed completed orders from rider #%d" % rider.rider_id)
                rider.orders = kept_orders
            kept_stops = [s for s in rider.stops if s["order"].status != ORDER_COMPLETED]
            if len(kept_stops) != len(rider.stops):
                actions.append("dropped stale stops from rider #%d" % rider.rider_id)
                rider.stops = kept_stops
            before = rider.state
            rider.refresh_state()
            if before != rider.state:
                actions.append(
                    "reset rider #%d state %d -> %d" % (rider.rider_id, before, rider.state)
                )
        for action in actions:
            logger.info("Recovery: %s", action)
        return actions


def init_system():
    """Initialize global variables and return a ready-to-use system manager.

    Returns:
        SystemManager: the manager bound to the freshly reset global state.
    """
    globalvar._init()
    logger.info("System initialized with funds=%s", settings.INITIAL_FUNDS)
    return SystemManager()
