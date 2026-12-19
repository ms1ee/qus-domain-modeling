"""Lottery rule engine: eligibility pools, fallback protection and drawing."""

import random

from lottery_system.models import Prize, User


CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_DRAWERS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


class LotteryManager:
    """Performs drawings while applying all lottery rules."""

    def __init__(self, users: list[User]):
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        # Whether each of the last two draws by Chen Qixian / Jin Duo contained
        # any Cheng Ru Group member (True = contained). Keeps at most two entries.
        self.last_two_draw_results: list[bool] = []
        self._rng = random.Random()

    def _winner_names(self) -> set[str]:
        return {u.name for u in self.winners}

    def _is_fallback_active(self) -> bool:
        """Cheng Ru protection: two consecutive results without Cheng Ru members."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winner_names = self._winner_names()
        pool = [u for u in self.users if u.name not in winner_names]

        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            # Special rule: only previous winners are filtered out.
            return pool

        if drawer == MA_JIAQI and self._is_fallback_active():
            # Fallback overrides avoidance groups: only Cheng Ru Group members.
            return [u for u in pool if u.department == CHENG_RU_GROUP]

        if prize.avoid_groups:
            avoid = set(prize.avoid_groups)
            pool = [u for u in pool if u.department not in avoid]
        return pool

    def describe_rules(self, prize: Prize) -> str:
        parts = [f"Lottery person: {prize.associated_drawer or 'None'}"]
        if prize.associated_drawer == LI_BIN:
            parts.append("Only previous winners are excluded (avoidance groups not applied)")
        else:
            parts.append("Previous winners are excluded")
            if prize.avoid_groups:
                parts.append(f"Avoid groups: {', '.join(prize.avoid_groups)}")
            else:
                parts.append("No avoidance groups")
        if prize.associated_drawer == MA_JIAQI and self._is_fallback_active():
            parts.append("Cheng Ru Group protection active: only Cheng Ru Group members are eligible")
        return "; ".join(parts)

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        winner = self._rng.choice(pool)
        self.winners.append(winner)
        return winner

    def finish_round(self, prize: Prize, round_winners: list[User]) -> None:
        """Update fallback state after a round completes."""
        if not round_winners:
            return
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(u.department == CHENG_RU_GROUP for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == MA_JIAQI:
            # The fallback protection has been applied; reset its tracking.
            self.last_two_draw_results = []
