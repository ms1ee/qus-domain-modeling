"""Lottery rule engine: eligibility filtering and winner drawing."""

import random

from lottery_system.models import Prize, User, is_cheng_ru, normalize_text

LI_BIN = "Li Bin"
MA_JIAQI = "Ma Jiaqi"
CHEN_QIXIAN = "Chen Qixian"
JIN_DUO = "Jin Duo"


class LotteryManager:
    """Executes lottery draws while applying all eligibility rules."""

    def __init__(self, users: list[User]) -> None:
        self._users: list[User] = list(users)
        self._won: set[str] = set()
        self._rng = random.Random()
        # Records whether each of the most recent draws by Chen Qixian / Jin Duo
        # produced a Cheng Ru Group member (True) or not (False).
        self.last_two_draw_results: list[bool] = []

    def has_won(self, user: User) -> bool:
        """Return True if the user has already won a prize in this lottery."""
        return normalize_text(user.name) in self._won

    def _is_drawer(self, prize: Prize, drawer_name: str) -> bool:
        return (
            prize.associated_drawer is not None
            and normalize_text(prize.associated_drawer) == normalize_text(drawer_name)
        )

    def _fallback_active(self) -> bool:
        """Cheng Ru protection applies when the last two results both had no Cheng Ru member."""
        return len(self.last_two_draw_results) == 2 and not any(self.last_two_draw_results)

    def _get_eligible_pool(self, prize: Prize) -> list[User]:
        """Return the users who may win the given prize right now."""
        candidates = [user for user in self._users if not self.has_won(user)]

        # Special rule: Li Bin's draws use relaxed filtering (avoid groups ignored).
        if self._is_drawer(prize, LI_BIN):
            return candidates

        # Fallback: Ma Jiaqi's pool is forced to Cheng Ru Group members,
        # even if that group is an avoidance group of the prize.
        if self._is_drawer(prize, MA_JIAQI) and self._fallback_active():
            forced = [user for user in candidates if is_cheng_ru(user)]
            if forced:
                return forced

        # Basic filtering: exclude previous winners and avoidance groups.
        avoid = {normalize_text(group) for group in prize.avoid_groups}
        return [
            user for user in candidates
            if normalize_text(user.department) not in avoid
        ]

    def describe_rules(self, prize: Prize) -> str:
        """Return a human-readable description of the rules for a prize round."""
        rules: list[str] = []
        forced = self._is_drawer(prize, MA_JIAQI) and self._fallback_active()
        if self._is_drawer(prize, LI_BIN):
            rules.append("relaxed rule for Li Bin (avoidance groups ignored)")
        elif forced:
            rules.append(
                "Cheng Ru Group protection active (only Cheng Ru Group members eligible)"
            )
        elif prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        rules.append("previous winners excluded")
        if prize.associated_drawer:
            rules.insert(0, f"lottery person: {prize.associated_drawer}")
        return "; ".join(rules)

    def draw(self, prize: Prize) -> User | None:
        """Draw one eligible winner for the prize. Returns None if no candidate remains."""
        pool = self._get_eligible_pool(prize)
        if not pool:
            return None
        user = self._rng.choice(pool)
        self._won.add(normalize_text(user.name))

        if self._is_drawer(prize, CHEN_QIXIAN) or self._is_drawer(prize, JIN_DUO):
            self.last_two_draw_results.append(is_cheng_ru(user))
            self.last_two_draw_results = self.last_two_draw_results[-2:]
        return user
