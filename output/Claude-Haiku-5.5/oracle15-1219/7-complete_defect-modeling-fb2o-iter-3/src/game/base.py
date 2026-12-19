"""Shared battle state machine: move history, undo, forfeit and real-time battle log caching."""

import time


class BaseGame:
    """Common behaviour for two-player board games.

    Constructing a game does not start it, read input, or touch the database.
    Call start() to create the battle record, then apply moves with apply_move_text().
    """

    GAME_TYPE = None
    CACHE_FLUSH_INTERVAL = 5
    SIDE_LABELS = {1: "先手", 2: "后手"}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.current_side = 1
        self.history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner_side = None
        self.pending_moves = 0
        self._undo_available = False

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def player_of(self, side):
        return self.player1 if side == 1 else self.player2

    def current_player(self):
        return self.player_of(self.current_side)

    def side_label(self, side):
        return self.SIDE_LABELS.get(side, str(side))

    def winner_name(self):
        if self.winner_side is None:
            return "和棋"
        return self.player_of(self.winner_side).name

    def move_sequence(self):
        return " ".join(entry["token"] for entry in self.history)

    def render(self):
        return self.board.render(self.board_style)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self):
        """Create the battle record in the database and return its game_id."""
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        self._record_operation("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def attach_record(self, game_id, start_time):
        """Attach to an existing (unfinished) battle record for recovery."""
        self.game_id = game_id
        self.start_time = start_time

    def restore(self, tokens):
        """Replay stored moves to rebuild the board state. Returns False if replay fails."""
        self._record_operation("resume", f"replay {len(tokens)} moves")
        for token in tokens:
            ok, _ = self.apply_move_text(token)
            if not ok:
                return False
        self._undo_available = False
        self.flush_progress()
        return True

    def save_progress(self):
        """Persist the current state of an unfinished battle."""
        if self.finished:
            return
        self.flush_progress()
        self._record_operation("suspend", f"saved after {len(self.history)} moves")

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def apply_move_text(self, text):
        raise NotImplementedError

    def _revert_board(self, entry):
        raise NotImplementedError

    def _commit_move(self, entry):
        """Record a successful move and flush the log cache every CACHE_FLUSH_INTERVAL moves."""
        self.history.append(entry)
        self._undo_available = True
        self.pending_moves += 1
        if self.pending_moves >= self.CACHE_FLUSH_INTERVAL:
            self.flush_progress()

    def _switch_side(self):
        self.current_side = 3 - self.current_side

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法撤销"
        if not self._undo_available or not self.history:
            return False, "只能撤销上一步走法"
        entry = self.history.pop()
        self._revert_board(entry)
        self.current_side = entry["side"]
        self._undo_available = False
        self._record_operation("undo", entry["token"])
        self.flush_progress()
        return True, f"已撤销上一步：{entry['token']}"

    def forfeit(self, side=None):
        """The given side (default: current side) gives up."""
        if self.finished:
            return False, "对局已结束"
        loser = self.current_side if side is None else side
        winner = 3 - loser
        self._record_operation("forfeit", f"side {loser} ({self.side_label(loser)}) forfeited")
        self._finish(winner)
        return True, f"{self.player_of(loser).name} 认输，{self.player_of(winner).name} 获胜"

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------
    def flush_progress(self):
        if self.game_id is None:
            return
        self.db_manager.update_game_progress(
            self.game_id, len(self.history), self.move_sequence()
        )
        self.pending_moves = 0

    def _finish(self, winner_side):
        self.finished = True
        self.winner_side = winner_side
        self.pending_moves = 0
        self._undo_available = False
        if self.game_id is not None:
            winner_id = None if winner_side is None else self.player_of(winner_side).player_id
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                time.time(),
                len(self.history),
                self.move_sequence(),
            )

    def _record_operation(self, operation_type, details):
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.add_operation_log(self.game_id, operation_type, details, time.time())
