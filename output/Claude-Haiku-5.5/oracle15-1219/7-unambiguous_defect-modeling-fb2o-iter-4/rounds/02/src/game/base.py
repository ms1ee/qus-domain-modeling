"""Shared battle-state logic: persistence caching, undo, forfeit and resume."""

import time

CACHE_INTERVAL = 5


class BaseGame:
    """Common behaviour for all board games.

    Subclasses implement make_move_from_text, render and _revert_move.
    Constructing a game neither starts it nor reads input.
    """

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.display_style = (config_manager.get_display_style()
                              if config_manager is not None else "standard")
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.finished = False
        self.winner = None
        self.status = "in_progress"
        self._history = []
        self._pending_logs = []
        self._undo_used = False
        self._replaying = False

    # ----- turn handling -----

    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    # ----- lifecycle -----

    def start(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id,
            self.start_time, self.display_style)
        self.log("start", f"对局开始: {self.player1.name} vs {self.player2.name}")
        self.flush()
        return self.game_id

    def restore(self, game_id, start_time, tokens):
        """Rebuild an unfinished battle from its stored move tokens."""
        self.game_id = game_id
        self.start_time = start_time
        self._replaying = True
        try:
            for token in tokens:
                ok, _ = self.make_move_from_text(token)
                if not ok:
                    return False
        finally:
            self._replaying = False
        self.log("resume", "对局从断点恢复")
        self.flush()
        return True

    def suspend(self):
        """Save the current state so the battle can be continued later."""
        if not self.finished:
            self.log("suspend", "对局暂停并保存")
        self.flush()

    # ----- logging and caching -----

    def log(self, operation_type, description):
        if self._replaying:
            return
        self._pending_logs.append((operation_type, description, time.time()))

    def flush(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))
        if self._pending_logs:
            self.db.save_operation_logs(self.game_id, self._pending_logs)
            self._pending_logs = []

    # ----- move bookkeeping -----

    def _commit_move(self, token, mover, info):
        self.moves.append(token)
        self._history.append(info)
        self._undo_used = False
        if not self._replaying:
            self.log("move", f"{mover.name} 走 {token}")
            if len(self.moves) % CACHE_INTERVAL == 0:
                self.flush()

    def _finish(self, winner, status):
        self.finished = True
        self.winner = winner
        self.status = status
        end_time = time.time()
        if winner is not None:
            self.log("finish", f"对局结束: {winner.name} 获胜")
        else:
            self.log("finish", "对局结束: 平局")
        self.flush()
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                end_time,
                len(self.moves),
                " ".join(self.moves),
                status,
            )

    def forfeit(self, player):
        if self.finished:
            return False, "对局已结束。"
        winner = self.opponent_of(player)
        self.log("forfeit", f"{player.name} 认输")
        self._finish(winner, "forfeited")
        return True, f"{player.name} 认输，{winner.name} 获胜。"

    def undo(self):
        """Undo only the last move; a second consecutive undo is refused."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "当前没有可悔的棋步。"
        if self._undo_used:
            return False, "只能悔棋一步，请先落子。"
        info = self._history.pop()
        token = self.moves.pop()
        self._revert_move(info)
        self._undo_used = True
        self.log("undo", f"悔棋: 撤销 {token}")
        self.flush()
        return True, f"已撤销 {token}"

    # ----- to be implemented by subclasses -----

    def make_move_from_text(self, text):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def _revert_move(self, info):
        raise NotImplementedError
