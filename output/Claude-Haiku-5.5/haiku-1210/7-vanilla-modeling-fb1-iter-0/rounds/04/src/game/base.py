"""Shared battle logic: move history, snapshots, logging, undo and results."""

import json
import time

from utils.console import read_line

REASON_TEXT = {
    "five_in_a_row": "五连获胜",
    "forfeit": "认输",
    "checkmate": "将死获胜",
    "stalemate": "困毙（无子可动，判负）",
    "draw": "和棋",
}

SNAPSHOT_INTERVAL = 5


class BaseGame:
    """Common state for a two-player battle.

    The move history is the single source of truth: undo and resume both
    rebuild the board by replaying the stored move tokens. Player 1 always
    moves first (Gomoku: black, Xiangqi: red).
    """

    GAME_TYPE = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner_id = None
        self.end_reason = None
        self.undo_available = False
        self.board = None

    # ----- hooks implemented by subclasses ------------------------------
    def _reset_board(self):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def play(self):
        raise NotImplementedError

    # ----- common helpers -----------------------------------------------
    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def _read(self, prompt):
        return read_line(prompt)

    def start_new(self):
        """Create the database record for a new battle."""
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.moves = []
        self._reset_board()
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self.save_snapshot()

    def resume(self, game_id, moves, start_time=None):
        """Restore an unfinished battle from its stored move list."""
        self.game_id = game_id
        self.start_time = start_time or time.time()
        self._rebuild(list(moves))
        self.undo_available = False
        self._log("resume", f"restored {len(self.moves)} moves")

    def _rebuild(self, tokens):
        self.moves = []
        self._reset_board()
        for token in tokens:
            if not self._apply_token(token):
                raise ValueError(f"非法走法记录: {token}")

    def _after_move(self):
        if len(self.moves) % SNAPSHOT_INTERVAL == 0:
            self.save_snapshot()

    def save_snapshot(self):
        if self.game_id is None:
            return
        self.db.save_snapshot(self.game_id, len(self.moves),
                              json.dumps(self.moves, ensure_ascii=False), time.time())

    def _log(self, operation, details=""):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, time.time(), details)

    def undo(self):
        """Undo only the last move (once per move)."""
        if not self.moves or not self.undo_available:
            print("无法悔棋：仅可撤销上一手，且每手只能撤销一次。")
            return False
        removed = self.moves[-1]
        self._rebuild(self.moves[:-1])
        self.undo_available = False
        self._log("undo", f"removed {removed}")
        self.save_snapshot()
        print(f"已撤销上一手 {removed}。")
        return True

    def forfeit(self):
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._log("forfeit", f"{loser.name} forfeited")
        self._finalize(winner, "forfeit")

    def suspend(self):
        """Save the current state so the battle can be continued later."""
        self.save_snapshot()
        self._log("suspend", f"{len(self.moves)} moves saved")
        print("对局已保存，可通过'继续对局'恢复。")

    def _finalize(self, winner, reason):
        self.finished = True
        self.winner_id = winner.player_id if winner else None
        self.end_reason = reason
        self._log("finish", reason)
        self.db.finish_game(self.game_id, self.winner_id, time.time(), len(self.moves),
                            " ".join(self.moves), reason, "finished")
        print(f"对局结束：{REASON_TEXT.get(reason, reason)}")
