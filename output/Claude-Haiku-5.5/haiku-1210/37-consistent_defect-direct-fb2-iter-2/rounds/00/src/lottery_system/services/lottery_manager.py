"""Lottery rule engine: eligibility filtering, special rules and fallback protection."""

import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru group"
LI_BIN = "Li Bin"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
MA_JIAQI = "Ma Jiaqi"


def _normalize(text: str | None) -> str:
    return (text or "").strip().casefold()


def _is_cheng_ru(user: User) -> bool:
    return _normalize(user.department) == _normalize(CHENG_RU_GROUP)


class LotteryManager:
    """Performs individual draws while enforcing all lottery rules.

    Rules:
    - Previous winners are never drawn again.
    - Members of a prize's avoidance groups are drawn only after all other
      eligible members are exhausted.
    - Special drawer "Li Bin": only previous winners are filtered out; avoidance
      groups are not applied.
    - Cheng Ru protection: if the last two draws by Chen Qixian / Jin Duo both
      contained no Cheng Ru group member, the next draw by Ma Jiaqi is limited to
      Cheng Ru group members (even if that group is an avoidance group). The
      trigger is consumed by that Ma Jiaqi draw.
    """

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._winner_names: set[str] = set()
        self.last_two_draw_results: list[bool] = []

    @property
    def winner_names(self) -> set[str]:
        return set(self._winner_names)

    def has_won(self, user: User) -> bool:
        return user.name in self._winner_names

    def _available_users(self) -> list[User]:
        return [u for u in self._users if u.name not in self._winner_names]

    @staticmethod
    def _drawer(prize: Prize) -> str:
        return _normalize(prize.associated_drawer)

    def _cheng_ru_protection_active(self) -> bool:
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users that may be drawn for the given prize right now."""
        available = self._available_users()
        drawer = self._drawer(prize)

        if drawer == _normalize(LI_BIN):
            return available

        if drawer == _normalize(MA_JIAQI) and self._cheng_ru_protection_active():
            protected = [u for u in available if _is_cheng_ru(u)]
            if protected:
                return protected

        avoid = {_normalize(g) for g in prize.avoid_groups}
        primary = [u for u in available if _normalize(u.department) not in avoid]
        if primary:
            return primary
        return [u for u in available if _normalize(u.department) in avoid]

    def draw_one(self, prize: Prize) -> User | None:
        """Draw a single winner for the prize. Returns None if no one is eligible."""
        drawer = self._drawer(prize)
        protection_applied = (
            drawer == _normalize(MA_JIAQI) and self._cheng_ru_protection_active()
        )

        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._winner_names.add(winner.name)

        if drawer in (_normalize(CHEN_QIXIAN), _normalize(JIN_DUO)):
            self.last_two_draw_results.append(_is_cheng_ru(winner))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        elif drawer == _normalize(MA_JIAQI) and protection_applied:
            self.last_two_draw_results = []

        return winner
