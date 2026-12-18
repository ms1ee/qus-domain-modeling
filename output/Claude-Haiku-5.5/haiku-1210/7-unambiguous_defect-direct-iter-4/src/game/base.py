"""Shared battle lifecycle: database records, move caching, recovery and forfeit."""
import time


class BaseGame:
    """Common logic for both board games."""

    GAME_TYPE = None
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.move_texts = []
        self.operation_log = []
        self.winner = None
        self.finished = False
        self._unsaved_moves = 0

    # ----- hooks for subclasses -----
    def get_current_player(self):
        raise NotImplementedError

    def _replay_move(self, text):
        raise NotImplementedError

    # ----- common helpers -----
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def opponent_of(self, player):
        if player is self.player1 or (
            player.player_id is not None and player.player_id == self.player1.player_id
        ):
            return self.player2
        return self.player1

    def start_game(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.log_operation("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id, move_texts=None):
        """Restore an unfinished battle from cached moves. Returns number of moves restored."""
        record = self.db_manager.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        if record["status"] != "ongoing":
            raise ValueError("该对局已结束")
        if move_texts is None:
            move_texts = self.db_manager.load_moves(game_id)
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.move_texts = []
        for text in move_texts:
            if not self._replay_move(text):
                raise ValueError(f"无法恢复第 {len(self.move_texts) + 1} 步: {text}")
            self.move_texts.append(text)
        self._unsaved_moves = 0
        self.log_operation("resume", f"恢复至第 {len(self.move_texts)} 步")
        return len(self.move_texts)

    def _record_move(self, text):
        self.move_texts.append(text)
        self._unsaved_moves += 1
        if self._unsaved_moves >= self.CACHE_INTERVAL:
            self.flush_moves()

    def flush_moves(self):
        if self.db_manager is None or self.game_id is None:
            return
        self.db_manager.save_moves(self.game_id, self.move_texts)
        self._unsaved_moves = 0

    def _drop_last_move(self):
        text = self.move_texts.pop()
        self.flush_moves()
        return text

    def log_operation(self, op_type, detail=""):
        self.operation_log.append((int(time.time()), op_type, detail))
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.log_operation(self.game_id, op_type, detail)

    def _finish(self, winner):
        """Finish the battle. winner is a Player or None (draw)."""
        self.finished = True
        self.winner = winner
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, int(time.time()), len(self.move_texts), list(self.move_texts)
        )
        self._unsaved_moves = 0
        result = winner.name if winner is not None else "和棋"
        self.log_operation("finish", f"结果: {result}")

    def forfeit(self, player=None):
        """Current (or given) player resigns; the opponent wins."""
        if self.finished:
            return False
        if player is None:
            player = self.get_current_player()
        self.log_operation("forfeit", f"{player.name} 认输")
        self._finish(self.opponent_of(player))
        return True

    def suspend(self):
        """Save progress so the battle can be resumed later."""
        if self.game_id is None or self.finished:
            return
        self.flush_moves()
        self.log_operation("suspend", f"暂存于第 {len(self.move_texts)} 步")
