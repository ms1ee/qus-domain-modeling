"""Shared battle lifecycle: record creation, move caching, undo, forfeit, suspend and recovery."""
import time

BATCH_SIZE = 5


class BattleLogCache:
    """Buffers moves and flushes the move sequence to the database every `batch_size` moves."""

    def __init__(self, db_manager, game_id, batch_size=BATCH_SIZE):
        self.db_manager = db_manager
        self.game_id = game_id
        self.batch_size = batch_size
        self.pending_move_count = 0
        self.last_flush_time = None

    def record_move(self, moves):
        self.pending_move_count += 1
        if self.pending_move_count >= self.batch_size:
            self.flush(moves)
            return True
        return False

    def flush(self, moves):
        self.db_manager.save_progress(self.game_id, len(moves), " ".join(moves))
        self.pending_move_count = 0
        self.last_flush_time = time.time()


class BaseGame:
    """Common state and flow for two-player board games."""

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.current_side = 0          # 0 = player1, 1 = player2
        self.move_notations = []
        self.game_id = None
        self.cache = None
        self.start_time = None
        self.end_time = None
        self.finished = False
        self.winner = None
        self.end_reason = ""
        self.last_move = None
        self.message = ""

    # ----- players -----
    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    def current_player(self):
        return self.player_for_side(self.current_side)

    def opponent_player(self):
        return self.player_for_side(1 - self.current_side)

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.display_style

    # ----- lifecycle -----
    def start(self):
        """Create the battle record in the database and mark it as unfinished."""
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = BattleLogCache(self.db_manager, self.game_id)
        self.db_manager.set_state("has_unfinished_battle", "1")
        self.db_manager.set_state("unfinished_game_id", str(self.game_id))
        self.log_operation("start", f"{self.GAME_TYPE} {self.player1.name} vs {self.player2.name}")
        return self.game_id

    def attach(self, game_id, notations, start_time=None):
        """Restore an unfinished battle from its stored move sequence."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else time.time()
        self.cache = BattleLogCache(self.db_manager, game_id)
        self.replay_moves(list(notations))
        self.log_operation("resume", f"resumed with {len(self.move_notations)} moves")

    def replay_moves(self, notations):
        raise NotImplementedError

    def log_operation(self, operation_type, details, player_id=None):
        if self.db_manager is not None:
            self.db_manager.log_operation(operation_type, player_id, self.game_id, details)

    def _refresh_unfinished_state(self):
        remaining = self.db_manager.get_unfinished_game()
        self.db_manager.set_state("has_unfinished_battle", "1" if remaining else "0")
        self.db_manager.set_state(
            "unfinished_game_id", str(remaining["game_id"]) if remaining else ""
        )

    def suspend(self):
        """Save progress fully and keep the battle recoverable."""
        if self.finished or self.game_id is None:
            return
        self.cache.flush(self.move_notations)
        self.log_operation("suspend", f"suspended after {len(self.move_notations)} moves")
        self._refresh_unfinished_state()

    def finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.end_reason = reason
        self.end_time = time.time()
        winner_id = winner.player_id if winner is not None else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, len(self.move_notations),
            " ".join(self.move_notations),
        )
        self.log_operation("finish", reason, winner_id)
        self._refresh_unfinished_state()

    def forfeit(self):
        loser = self.current_player()
        self.log_operation("forfeit", f"{loser.name} forfeits", loser.player_id)
        self.finish(self.opponent_player(), "forfeit")

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False
        if self.last_move is None:
            self.message = "没有可以悔棋的步骤（只能撤销最后一步）。"
            return False
        mover = self.current_player()
        notation = self._revert_last_move()
        self.last_move = None
        self.cache.flush(self.move_notations)
        self.log_operation("undo", f"undo move {notation}", mover.player_id)
        self.message = f"已悔棋：撤销 {notation}"
        return True

    def _revert_last_move(self):
        raise NotImplementedError

    def result_text(self):
        if self.winner is not None:
            return f"对局结束：{self.winner.name} 获胜（{self.end_reason}）"
        return f"对局结束：和棋（{self.end_reason}）"
