"""Player profile model and profile management."""
import re
import time
import uuid

NAME_PATTERN = re.compile(r"\w{1,12}")
DEFAULT_MAX_PROFILES = 20


class Player:
    """A player profile."""

    def __init__(self, player_id, name, created_at=None):
        self.player_id = player_id
        self.name = name
        self.created_at = created_at if created_at is not None else time.time()

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"


class PlayerManager:
    """Creates, deletes and lists player profiles with a maximum profile count."""

    def __init__(self, db_manager, config_manager=None):
        self.db_manager = db_manager
        self.config_manager = config_manager

    def max_profiles(self):
        if self.config_manager is not None:
            return self.config_manager.get_max_player_profiles()
        return DEFAULT_MAX_PROFILES

    def get_creation_error(self, name):
        """Return a Chinese error message if the name cannot be used, otherwise None."""
        if not isinstance(name, str) or not name.strip():
            return "玩家名称不能为空。"
        name = name.strip()
        if not NAME_PATTERN.fullmatch(name):
            return "玩家名称只能包含字母、数字、汉字或下划线，长度为1-12个字符。"
        if self.db_manager.count_players() >= self.max_profiles():
            return f"玩家档案已达到上限（{self.max_profiles()}个），请先删除部分玩家。"
        if any(player.name == name for player in self.list_players()):
            return "该玩家名称已存在。"
        return None

    @staticmethod
    def _generate_id():
        return "P" + uuid.uuid4().hex[:8].upper()

    def create_player(self, name):
        if self.get_creation_error(name) is not None:
            return None
        name = name.strip()
        player_id = self._generate_id()
        created_at = time.time()
        if not self.db_manager.create_player(player_id, name, created_at):
            return None
        return Player(player_id, name, created_at)

    def delete_player(self, player_id):
        return self.db_manager.delete_player(player_id)

    def get_player(self, player_id):
        row = self.db_manager.get_player(player_id)
        if row is None:
            return None
        return Player(row["player_id"], row["name"], row["created_at"])

    def list_players(self):
        return [Player(row["player_id"], row["name"], row["created_at"])
                for row in self.db_manager.get_players()]
