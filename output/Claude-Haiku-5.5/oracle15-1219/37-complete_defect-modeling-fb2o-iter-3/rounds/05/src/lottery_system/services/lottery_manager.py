"""Lottery rule engine: eligibility pools, fallback protection and drawing."""

import random

from lottery_system.models import Prize, User


CHENG_RU_GROUP = "Cheng Ru Group"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"
LI_BIN = "Li Bin"
LOTTERY_DRAWERS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


def _norm_group(name: str | None) -> str:
    """Normalize a department/group name for comparison (case and spacing insensitive)."""
    return " ".join((name or "").split()).casefold()


_CHENG_RU_KEY = _norm_group(CHENG_RU_GROUP)


def _is_cheng_ru(user: User) -> bool:
    return _norm_group(user.department) == _CHENG_RU_KEY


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
        """Cheng Ru protection: the last two results contain no Cheng Ru members."""
        if len(self.last_two_draw_results) < 2:
            return False
        return not any(self.last_two_draw_results[-2:])

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        winner_names = self._winner_names()
        pool = [u for u in self.users if u.name not in winner_names]

        drawer = prize.associated_drawer
        if drawer == LI_BIN:
            # Special rule: only previous winners are filtered out.
            return pool

        if drawer == MA_JIAQI and self._is_fallback_active():
            # Fallback overrides avoidance groups: only Cheng Ru Group members.
            return [u for u in pool if _is_cheng_ru(u)]

        if prize.avoid_groups:
            avoid = {_norm_group(g) for g in prize.avoid_groups}
            pool = [u for u in pool if _norm_group(u.department) not in avoid]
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
        """Update fallback state after a round completes.

        Each completed round of Chen Qixian or Jin Duo records whether its
        results contained any Cheng Ru Group member.
        """
        drawer = prize.associated_drawer
        if drawer in (CHEN_QIXIAN, JIN_DUO):
            has_cheng_ru = any(_is_cheng_ru(u) for u in round_winners)
            self.last_two_draw_results.append(has_cheng_ru)
            self.last_two_draw_results = self.last_two_draw_results[-2:]
