"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.models import normalize

LI_BIN = "Li Bin"
FALLBACK_WATCHED_DRAWERS = ("Chen Qixian", "Jin Duo")
FALLBACK_TARGET_DRAWER = "Ma Jiaqi"
CHENG_RU_GROUP = "Cheng Ru Group"


class LotteryManager:
    """Runs eligibility checks and draws winners for lottery rounds."""

    def __init__(self, users):
        self._users = list(users)
        self._winner_keys = set()
        # Results of the last two watched draws (Chen Qixian / Jin Duo):
        # True if that round produced at least one Cheng Ru group member.
        self.last_two_draw_results = []
        self._rng = random.Random()

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _is_drawer(prize, person):
        return bool(prize.associated_drawer) and normalize(prize.associated_drawer) == normalize(person)

    @staticmethod
    def _in_group(user, group):
        return normalize(user.department) == normalize(group)

    def _fallback_active(self):
        """Fallback triggers when the last two watched draws both had no Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    # ----- rule engine ---------------------------------------------------
    def _get_eligible_pool(self, prize):
        """Return the users who may be drawn for the given prize right now."""
        # Anti-duplication: previous winners are always excluded.
        available = [user for user in self._users if normalize(user.name) not in self._winner_keys]

        # Special rule: Li Bin's prizes use relaxed filtering (avoidance groups waived).
        if self._is_drawer(prize, LI_BIN):
            return available

        # Fallback (Cheng Ru group protection): forced pool, overrides avoidance groups.
        if self._is_drawer(prize, FALLBACK_TARGET_DRAWER) and self._fallback_active():
            return [user for user in available if self._in_group(user, CHENG_RU_GROUP)]

        # Basic filtering: exclude members of the prize's avoidance groups.
        avoid = {normalize(group) for group in prize.avoid_groups}
        return [user for user in available if normalize(user.department) not in avoid]

    def has_eligible(self, prize):
        """Return True if at least one participant can currently be drawn for the prize."""
        return bool(self._get_eligible_pool(prize))

    def describe_rule(self, prize):
        """Human-readable rule description for a lottery round."""
        rules = ["Previous winners excluded"]
        if prize.avoid_groups and not self._is_drawer(prize, LI_BIN):
            rules.append("Avoids group(s): " + ", ".join(prize.avoid_groups))
        elif not prize.avoid_groups:
            rules.append("No group avoidance")
        if self._is_drawer(prize, LI_BIN):
            rules.append("Relaxed rules: group avoidance waived")
        if self._is_drawer(prize, FALLBACK_TARGET_DRAWER) and self._fallback_active():
            rules.append(f"Fallback active: only {CHENG_RU_GROUP} members are eligible")
        if prize.associated_drawer:
            rules.append(f"Lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    # ----- drawing -------------------------------------------------------
    def draw_one(self, prize):
        """Draw a single winner for the prize. Returns the User, or None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._winner_keys.add(normalize(user.name))
        return user

    def finish_round(self, prize, round_winners):
        """Update fallback state after a round has ended."""
        if self._is_drawer(prize, FALLBACK_TARGET_DRAWER):
            # Fallback protection has been applied; reset the watch window.
            self.last_two_draw_results = []
        elif any(self._is_drawer(prize, person) for person in FALLBACK_WATCHED_DRAWERS):
            hit = any(self._in_group(user, CHENG_RU_GROUP) for user in round_winners)
            self.last_two_draw_results = (self.last_two_draw_results + [hit])[-2:]
