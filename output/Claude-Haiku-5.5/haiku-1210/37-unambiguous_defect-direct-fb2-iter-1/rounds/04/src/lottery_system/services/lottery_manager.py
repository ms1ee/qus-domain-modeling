import random

from lottery_system.models import Prize, User

CHENG_RU_GROUP = "Cheng Ru Group"
LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"
PRECEDING_DRAWERS = (CHEN_QIXIAN, JIN_DUO)


def _norm(text: str | None) -> str:
    return (text or "").strip().casefold()


def _same(a: str | None, b: str | None) -> bool:
    return _norm(a) != "" and _norm(a) == _norm(b)


def _is_cheng_ru(user: User) -> bool:
    return _same(user.department, CHENG_RU_GROUP)


class LotteryManager:
    """Applies the lottery rule engine and draws winners."""

    def __init__(self, users: list[User]) -> None:
        self.users: list[User] = list(users)
        self.winners: list[User] = []
        self._winner_keys: set[str] = set()
        # Records whether each of the most recent draws by Chen Qixian / Jin Duo
        # produced a Cheng Ru Group member. Kept to the last two entries.
        self.last_two_draw_results: list[bool] = []

    @staticmethod
    def _key(user: User) -> str:
        return _norm(user.name)

    def is_winner(self, user: User) -> bool:
        return self._key(user) in self._winner_keys

    def fallback_active(self) -> bool:
        """True when neither of the last two results contained a Cheng Ru Group member."""
        return (
            len(self.last_two_draw_results) >= 2
            and not any(self.last_two_draw_results[-2:])
        )

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        candidates = [user for user in self.users if not self.is_winner(user)]
        drawer = prize.associated_drawer

        # Fallback protection: Ma Jiaqi's draw is limited to Cheng Ru Group members,
        # even if the group is an avoidance group of this prize.
        if _same(drawer, MA_JIAQI) and self.fallback_active():
            return [user for user in candidates if _is_cheng_ru(user)]

        # Special rule: Li Bin's draw uses relaxed filtering (avoidance groups ignored).
        if _same(drawer, LI_BIN):
            return candidates

        avoid = [group for group in prize.avoid_groups if _norm(group)]
        return [
            user
            for user in candidates
            if not any(_same(user.department, group) for group in avoid)
        ]

    def _record_winner(self, user: User) -> None:
        self.winners.append(user)
        self._winner_keys.add(self._key(user))

    def draw_one(self, prize: Prize) -> User | None:
        """Draw one winner for the prize. Returns None if no eligible candidate exists."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None

        winner = random.choice(pool)
        self._record_winner(winner)

        drawer = prize.associated_drawer
        if any(_same(drawer, name) for name in PRECEDING_DRAWERS):
            self.last_two_draw_results = (
                self.last_two_draw_results + [_is_cheng_ru(winner)]
            )[-2:]
        elif _same(drawer, MA_JIAQI):
            # Ma Jiaqi's turn has been taken; the protection cycle restarts.
            self.last_two_draw_results = []
        return winner

    def describe_rules(self, prize: Prize) -> str:
        """Human-readable description of the rules applied to a prize round."""
        drawer = prize.associated_drawer
        parts = [f"Lottery person: {drawer or 'not specified'}"]

        if _same(drawer, MA_JIAQI) and self.fallback_active():
            parts.append(
                "Cheng Ru Group protection active: pool limited to Cheng Ru Group members"
            )
        elif _same(drawer, LI_BIN):
            parts.append(
                "Relaxed rules: avoidance groups ignored, previous winners still excluded"
            )
        else:
            avoid = ", ".join(prize.avoid_groups) or "none"
            parts.append(f"Avoidance groups: {avoid}")

        parts.append("Previous winners are excluded")
        parts.append(f"Eligible candidates: {len(self._get_eligible_pool(prize))}")
        return "; ".join(parts)
