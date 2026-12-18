"""Player model and player management."""

import time

MAX_PLAYERS = 10
MAX_NAME_LENGTH = 20


class Player:
    def __init__(self, player_id, name):
        self.player_id = player_id
        self.name = name

    def __repr__(self):
        return f"Player(player_id={self.player_id!r}, name={self.name!r})"

    def __eq__(self, other):
        return isinstance(other, Player) and other.player_id == self.player_id

    def __hash__(self):
        return hash(self.player_id)


class PlayerManager:
    def __init__(self, db_manager, max_players=MAX_PLAYERS):
        self.db = db_manager
        self.max_players = max_players

    def list_players(self):
        return [Player(r["player_id"], r["name"]) for r in self.db.list_players()]

    def get_player(self, player_id):
        row = self.db.get_player(player_id)
        return Player(row["player_id"], row["name"]) if row else None

    def create_player(self, name):
        name = (name or "").strip()
        if not name or len(name) > MAX_NAME_LENGTH:
            return None
        existing = self.list_players()
        if len(existing) >= self.max_players:
            return None
        if any(p.name.lower() == name.lower() for p in existing):
            return None
        used = {p.player_id for p in existing}
        player_id = None
        for i in range(1, 1000):
            candidate = f"P{i:03d}"
            if candidate not in used:
                player_id = candidate
                break
        if player_id is None:
            return None
        if not self.db.add_player(player_id, name, time.time()):
            return None
        return Player(player_id, name)

    def delete_player(self, player_id):
        return self.db.delete_player(player_id)
