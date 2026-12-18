"""Shared battle lifecycle: recording, caching, undo, recovery and finishing."""
import json
import time


class BaseGame:
    GAME_TYPE = ""
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.can_undo = False
        self.finished = False
        self.winner = None

    # ----- hooks for subclasses -----
    def _player_for_color(self, color):
        raise NotImplementedError

    def _replay(self, move):
        raise NotImplementedError

    def _undo_last(self, move):
        raise NotImplementedError

    def _format_move(self, move):
        raise NotImplementedError

    # ----- common helpers -----
    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def start_session(self):
        """Creates the battle record in the database when the battle actually starts."""
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.set_unfinished_game(self.game_id, self.start_time)
        self.db.log_operation(
            self.game_id, "start", f"{self.player1.name} vs {self.player2.name}"
        )

    def restore(self, game_id, saved_moves):
        """Restores board state of an unfinished battle from cached move list."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局记录不存在")
        if record["status"] == "finished":
            raise ValueError("对局已结束")
        self.game_id = game_id
        self.start_time = record["start_time"]
        for move in saved_moves:
            self._replay(tuple(move))
        self.can_undo = False
        self.db.log_operation(game_id, "restore", f"moves={len(self.moves)}")

    def _after_move(self):
        self.db.log_operation(self.game_id, "move", self._format_move(self.moves[-1]))
        if len(self.moves) % self.CACHE_INTERVAL == 0:
            self.save_cache()

    def undo(self):
        """Undoes only the last move. Returns True on success."""
        if not self.can_undo or not self.moves:
            return False
        move = self.moves.pop()
        self._undo_last(move)
        self.can_undo = False
        self.db.log_operation(self.game_id, "undo", self._format_move(move))
        self.save_cache()
        return True

    def save_cache(self):
        if self.game_id is None:
            return
        data = json.dumps([list(m) for m in self.moves])
        self.db.save_cache(self.game_id, len(self.moves), data)

    def save_state(self):
        """Saves battle for later recovery (used on suspend / abnormal exit)."""
        if self.game_id is None or self.finished:
            return
        self.save_cache()
        self.db.set_unfinished_game(self.game_id, time.time())
        self.db.log_operation(self.game_id, "suspend", f"moves={len(self.moves)}")

    def forfeit(self, player):
        winner = self.opponent_of(player)
        self.db.log_operation(self.game_id, "forfeit", f"{player.name} resigned")
        self.finish(winner)

    def finish(self, winner):
        """Finishes the battle. winner is a Player or None for a draw."""
        self.finished = True
        self.winner = winner
        end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        sequence = " ".join(self._format_move(m) for m in self.moves)
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.moves), sequence)
        result = winner.name if winner is not None else "draw"
        self.db.log_operation(self.game_id, "finish", f"result={result}")
