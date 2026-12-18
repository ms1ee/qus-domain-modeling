"""Shared battle flow: record creation, checkpoints, finishing and resuming."""
import time


class BaseBattle:
    """Common behaviour for board game battles."""

    GAME_TYPE = None
    GAME_NAME = "对局"
    SAVE_INTERVAL = 5
    CANCEL_COMMANDS = ("quit", "exit", "save", "q")
    FORFEIT_COMMANDS = ("forfeit", "resign", "giveup")

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.winner = None
        self.finished = False
        self.operation_log = []
        self._saved_count = 0

    @property
    def winner_id(self):
        return self.winner.player_id if self.winner else None

    def current_player(self):
        """Player1 always moves first (black in gomoku, red in xiangqi)."""
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _serialize_moves(self):
        return " ".join(self.moves)

    def _log(self, text):
        self.operation_log.append((time.time(), text))
        if self.game_id is not None:
            self.db_manager.add_game_log(self.game_id, text)

    def _ensure_record(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self._log("开始对局")

    def _checkpoint(self, force=False):
        """Cache progress every SAVE_INTERVAL moves (or immediately when forced)."""
        if self.game_id is None or self.finished:
            return
        count = len(self.moves)
        if force or (count % self.SAVE_INTERVAL == 0 and count != self._saved_count):
            self.db_manager.update_game_progress(self.game_id, count, self._serialize_moves())
            self._saved_count = count

    def _finish(self, winner):
        self._ensure_record()
        self.winner = winner
        self.finished = True
        self.end_time = time.time()
        self.db_manager.finish_game(
            self.game_id,
            self.winner_id,
            self.end_time,
            len(self.moves),
            self._serialize_moves(),
        )
        if winner is None:
            self._log("对局结束：平局")
        else:
            self._log(f"对局结束：{winner.name} 获胜")

    def _ask(self, prompt):
        try:
            return input(prompt)
        except EOFError:
            return "quit"

    def _reset_state(self):
        """Reset game-specific board state (overridden by subclasses)."""

    def _apply_token(self, token):
        """Apply one stored move token during resume. Returns True when applied."""
        raise NotImplementedError

    def _game_loop(self):
        raise NotImplementedError

    def resume(self, game_id, move_sequence):
        """Restore an unfinished battle by replaying its stored move tokens."""
        record = self.db_manager.get_game(game_id)
        self.game_id = game_id
        self.start_time = record["start_time"] if record else time.time()
        self._reset_state()
        self.moves = []
        for token in (move_sequence or "").split():
            if not self._apply_token(token):
                raise ValueError(f"无法恢复走法 {token}")
        self._saved_count = len(self.moves)
        self._log("恢复对局")

    def run(self):
        """Run the interactive loop. Returns the winner's player_id, or None."""
        if self.finished:
            print("该对局已经结束。")
            return self.winner_id
        self._ensure_record()
        print(f"\n=== {self.GAME_NAME}: {self.player1.name} vs {self.player2.name} ===")
        try:
            self._game_loop()
        finally:
            if not self.finished:
                self._checkpoint(force=True)
        return self.winner_id
