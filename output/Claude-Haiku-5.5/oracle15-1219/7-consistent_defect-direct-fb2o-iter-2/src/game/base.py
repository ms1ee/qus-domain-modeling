"""Shared battle-session logic: move history, undo, forfeit, and database caching."""

import time

FLUSH_INTERVAL = 5


class BaseBoardGame:
    """Common state machine for two-player board games.

    Subclasses implement:
      render(), _try_move(text) -> (ok, message, undo_record),
      _undo_move(undo_record), _is_winning_state(undo_record), and optionally _is_draw().
    Each undo_record must contain a "text" key holding the canonical move text.
    """

    GAME_TYPE = ""
    SIDE_NAMES = ("先手", "后手")

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.turn_index = 0
        self.persisted_count = 0
        self.can_undo = False
        self.finished = False
        self.winner = None
        self.operation_log = []

    # ----------------------------------------------------------- properties
    @property
    def players(self):
        return (self.player1, self.player2)

    @property
    def current_player(self):
        return self.players[self.turn_index]

    @property
    def opponent_player(self):
        return self.players[1 - self.turn_index]

    @property
    def move_texts(self):
        return [undo["text"] for undo in self.history]

    def move_sequence_text(self):
        return " ".join(self.move_texts)

    def current_side_name(self):
        return self.SIDE_NAMES[self.turn_index]

    def log(self, message):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append(f"[{stamp}] {message}")

    # ------------------------------------------------------------ lifecycle
    def start(self):
        """Create the battle record in the database."""
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self.log(f"对局开始: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, move_texts):
        """Rebuild an unfinished battle by replaying its recorded moves."""
        self.game_id = game_id
        for text in move_texts:
            ok, message, undo = self._try_move(text)
            if not ok:
                raise ValueError(f"录像中的走法 {text} 无法重放: {message}")
            self.history.append(undo)
            self.turn_index ^= 1
        self.can_undo = False
        self.persisted_count = len(self.history)
        self.log(f"对局恢复, 已重放 {len(self.history)} 手")

    # -------------------------------------------------------------- actions
    def make_move(self, text):
        """Attempt a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束。"
        ok, message, undo = self._try_move(text)
        if not ok:
            return False, message
        mover = self.current_player
        won = self._is_winning_state(undo)
        self.history.append(undo)
        self.can_undo = True
        self.turn_index ^= 1
        self.log(f"{mover.name} 走子 {undo['text']}")
        if won:
            self.finish(mover)
        elif self._is_draw():
            self.finish(None)
        else:
            self._maybe_flush()
        return True, message

    def undo_last(self):
        """Undo only the most recent move. Returns (success, message)."""
        if self.finished or not self.can_undo or not self.history:
            return False, "当前无法悔棋（只能撤销上一手）。"
        undo = self.history.pop()
        self._undo_move(undo)
        self.turn_index ^= 1
        self.can_undo = False
        self.log(f"悔棋: 撤销 {undo['text']}")
        self._sync_db()
        return True, f"已撤销 {undo['text']}"

    def forfeit(self):
        """The current player resigns. Returns a message."""
        if self.finished:
            return "对局已经结束。"
        loser = self.current_player
        winner = self.opponent_player
        self.log(f"{loser.name} 认输")
        self.finish(winner)
        return f"{loser.name} 认输, {winner.name} 获胜。"

    def finish(self, winner):
        """Finish the battle. winner None means a draw."""
        self.finished = True
        self.winner = winner
        self.log("对局结束" + (f", 胜者: {winner.name}" if winner else ", 和棋"))
        if self.game_id is not None:
            self._sync_db()
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                int(time.time()),
                len(self.history),
                self.move_sequence_text(),
            )

    def flush(self):
        """Write any cached moves to the database."""
        if self.game_id is not None and self.persisted_count != len(self.history):
            self._sync_db()

    def _maybe_flush(self):
        if len(self.history) - self.persisted_count >= FLUSH_INTERVAL:
            self._sync_db()

    def _sync_db(self):
        if self.game_id is None:
            return
        self.db_manager.save_moves(self.game_id, self.move_texts)
        self.persisted_count = len(self.history)

    # ------------------------------------------------------- hooks (abstract)
    def render(self):
        raise NotImplementedError

    def _try_move(self, text):
        raise NotImplementedError

    def _undo_move(self, undo):
        raise NotImplementedError

    def _is_winning_state(self, undo):
        raise NotImplementedError

    def _is_draw(self):
        return False
