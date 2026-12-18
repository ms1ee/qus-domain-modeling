"""Shared persistence and turn-flow helpers for two-player board games."""

import time


class BaseGame:
    """Common state, persistence, recovery and finish logic for board games.

    Subclasses implement _execute(token) which validates and applies a move
    token to the in-memory board (without touching the database) and toggles
    the side to move on success.
    """

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        if player1 is None or player2 is None:
            raise ValueError("two players are required")
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.move_tokens = []
        self.current_index = 0  # 0 -> player1, 1 -> player2

    @property
    def players(self):
        return (self.player1, self.player2)

    @property
    def current_player(self):
        return self.players[self.current_index]

    def _next_turn(self):
        self.current_index ^= 1

    def _begin(self, game_id=None):
        """Create a new battle record, or resume an existing one by replaying its moves."""
        if game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
                self.start_time)
            self.move_tokens = []
            return
        row = self.db.get_game(game_id)
        if row is None:
            raise ValueError(f"对局 {game_id} 不存在")
        if row["game_type"] != self.GAME_TYPE:
            raise ValueError("对局类型不匹配")
        if row["status"] != "ongoing":
            raise ValueError("对局已结束，无法恢复")
        self.game_id = game_id
        self.start_time = row["start_time"]
        tokens = self.db.get_moves(game_id)
        self.move_tokens = []
        self.current_index = 0
        for token in tokens:
            if not self._execute(token):
                raise ValueError("对局记录损坏，无法恢复")
            self.move_tokens.append(token)
        self.db.add_operation_log(game_id, "resume", f"恢复至第{len(tokens)}步")

    def _record_move(self, token):
        self.move_tokens.append(token)
        self.db.record_move(self.game_id, token)

    def _pop_move(self):
        if not self.move_tokens:
            return None
        token = self.move_tokens.pop()
        self.db.remove_last_move(self.game_id)
        return token

    def _log(self, op_type, detail=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, op_type, detail)

    def _finish(self, winner_index, reason):
        self.finished = True
        self.winner = None if winner_index is None else self.players[winner_index]
        winner_id = None if self.winner is None else self.winner.player_id
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            len(self.move_tokens), list(self.move_tokens))
        self._log("finish", reason)

    def suspend(self):
        """Persist cached moves so the battle can be continued later."""
        if self.game_id is not None and not self.finished:
            self.db.flush_game(self.game_id)

    def _execute(self, token):
        raise NotImplementedError
