"""Lottery rule engine: eligible pool calculation and draws."""
from __future__ import annotations

import random

from lottery_system.models import Prize, User


CHENG_RU_GROUP = "Cheng Ru group"
PROTECTION_DRAWERS = ("chen qixian", "jin duo")
FALLBACK_DRAWER = "ma jiaqi"
SPECIAL_DRAWER = "li bin"


def _norm(text: str | None) -> str:
    return text.strip().casefold() if text else ""


def describe_prize_rules(prize: Prize) -> str:
    """Human-readable description of the rules applied to a prize."""
    drawer = _norm(prize.associated_drawer)
    rules = ["Previous winners are excluded"]
    if prize.associated_drawer:
        rules.append(f"Lottery person: {prize.associated_drawer}")

    avoid_text = ", ".join(prize.avoid_groups) if prize.avoid_groups else ""
    if drawer == SPECIAL_DRAWER:
        rules.append("Relaxed rules: avoidance groups are not applied")
    elif drawer == FALLBACK_DRAWER:
        rules.append(
            "Cheng Ru group protection: if neither of the last two draws by "
            "Chen Qixian or Jin Duo included a Cheng Ru group member, only "
            "Cheng Ru group members are eligible (avoidance groups overridden)"
        )
        if avoid_text:
            rules.append(f"Avoided groups: {avoid_text} (overridden when protection is active)")
    elif avoid_text:
        rules.append(f"Avoided groups: {avoid_text}")
    else:
        rules.append("No avoidance groups")
    return "; ".join(rules)


class LotteryManager:
    """Performs draws for a list of users while enforcing lottery rules."""

    def __init__(self, users, rng: random.Random | None = None) -> None:
        self.users: list[User] = list(users)
        self._rng = rng or random.Random()
        self._winner_names: set[str] = set()
        self.winners: list[User] = []
        # Results of the most recent draws by Chen Qixian / Jin Duo:
        # True if the winner belonged to the Cheng Ru group.
        self.last_two_draw_results: list[bool] = []

    def is_winner(self, user: User) -> bool:
        return user.name in self._winner_names

    def _fallback_active(self) -> bool:
        """Protection triggers when the last two results both lack Cheng Ru members."""
        return len(self.last_two_draw_results) >= 2 and not any(self.last_two_draw_results[-2:])

    def fallback_applies(self, prize: Prize) -> bool:
        """True if the Cheng Ru group protection currently restricts this prize."""
        return _norm(prize.associated_drawer) == FALLBACK_DRAWER and self._fallback_active()

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        available = [user for user in self.users if not self.is_winner(user)]
        drawer = _norm(prize.associated_drawer)

        # Cheng Ru group protection (Ma Jiaqi): forced to Cheng Ru members.
        if drawer == FALLBACK_DRAWER and self._fallback_active():
            return [user for user in available if user.department == CHENG_RU_GROUP]

        # Special rule (Li Bin): relaxed filtering, avoidance groups not applied.
        if drawer == SPECIAL_DRAWER:
            return available

        # Basic filtering: exclude avoidance groups.
        avoided = set(prize.avoid_groups)
        return [user for user in available if user.department not in avoided]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one eligible winner for the prize. Returns None if no one is eligible."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = self._rng.choice(pool)
        self._winner_names.add(winner.name)
        self.winners.append(winner)

        drawer = _norm(prize.associated_drawer)
        if drawer in PROTECTION_DRAWERS:
            self.last_two_draw_results.append(winner.department == CHENG_RU_GROUP)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return winner

    def finish_round(self, prize: Prize) -> None:
        """Called when a round ends. Consumes the protection state after Ma Jiaqi's round."""
        if _norm(prize.associated_drawer) == FALLBACK_DRAWER:
            self.last_two_draw_results = []
