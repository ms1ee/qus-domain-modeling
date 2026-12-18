"""Shared battle engine: turn handling, move history, undo, forfeit, caching and persistence."""
import time
from dataclasses import dataclass
from typing import Any

FLUSH_INTERVAL = 5


@dataclass
class MoveRecord:
    step: int
    player: Any
    text: str
    move: Any
    undo_info: Any = None


class BoardGame:
    """Base class for two-player turn-based board games.

    Subclasses implement the rule hooks: check_move, apply_move, revert_move,
    format_move, check_outcome, render. Optional hooks: describe_move_effects,
    handle_extra_command.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    FLUSH_INTERVAL = FLUSH_INTERVAL

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.current_player = player1
        self.history = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.started = False
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result_reason = ""
        self._pending_logs = []
        self._unflushed = 0
        self._can_undo = False

    # ------------------------------------------------------------ hooks
    def check_move(self, text):
        """Return (move, None) if the text is a legal move for the current player, else (None, message)."""
        raise NotImplementedError

    def apply_move(self, move):
        raise NotImplementedError

    def revert_move(self, record):
        raise NotImplementedError

    def format_move(self, move):
        raise NotImplementedError

    def check_outcome(self, move):
        """Return None to continue, or (winner_or_None, reason) when the game ends."""
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def describe_move_effects(self, move):
        return ""

    def handle_extra_command(self, command):
        return None

    # ------------------------------------------------------------ helpers
    def board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def opponent_of(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _switch_turn(self):
        self.current_player = self.opponent_of(self.current_player)

    def move_sequence_text(self):
        return " ".join(record.text for record in self.history)

    def result_text(self):
        if self.winner is not None:
            return f"{self.winner.name} 获胜（{self.result_reason}）"
        return f"和棋（{self.result_reason}）"

    def _log(self, action, detail=""):
        self._pending_logs.append((len(self.history), action, detail, int(time.time())))

    def _write_logs(self):
        if self._pending_logs and self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_logs(self.game_id, self._pending_logs)
        self._pending_logs = []

    def _flush(self):
        """Persist cached progress (moves and logs)."""
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.update_game_progress(self.game_id, len(self.history), self.move_sequence_text())
        self._write_logs()
        self._unflushed = 0

    # ------------------------------------------------------------ lifecycle
    def start(self, start_time=None):
        if self.started:
            return self.game_id
        self.start_time = int(time.time() if start_time is None else start_time)
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self.started = True
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self._flush()
        return self.game_id

    def resume(self, game_id, start_time, move_sequence):
        """Restore an unfinished battle from its persisted move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        self.started = True
        self.replay(move_sequence or "")
        self._log("resume", f"从第 {len(self.history)} 手恢复对局")
        self._flush()

    def replay(self, sequence):
        """Replay a space-separated move sequence without touching the database."""
        for token in sequence.split():
            move, error = self.check_move(token)
            if error:
                raise ValueError(f"走法 '{token}' 无效: {error}")
            mover = self.current_player
            undo_info = self.apply_move(move)
            self.history.append(MoveRecord(len(self.history) + 1, mover, self.format_move(move), move, undo_info))
            outcome = self.check_outcome(move)
            if outcome is not None:
                self.finished = True
                self.winner = outcome[0]
                self.result_reason = outcome[1]
                break
            self._switch_turn()
        self._can_undo = False
        self._unflushed = 0

    # ------------------------------------------------------------ actions
    def submit_move(self, text):
        """Try to play a move. Returns (success, message)."""
        if not self.started:
            self.start()
        if self.finished:
            return False, "对局已结束"
        move, error = self.check_move(text)
        if error:
            return False, error
        mover = self.current_player
        notation = self.format_move(move)
        undo_info = self.apply_move(move)
        self.history.append(MoveRecord(len(self.history) + 1, mover, notation, move, undo_info))
        self._can_undo = True
        self._log("move", f"{mover.name} 走 {notation}")
        self._unflushed += 1
        effects = self.describe_move_effects(move)
        outcome = self.check_outcome(move)
        if outcome is None:
            self._switch_turn()
            if self._unflushed >= self.FLUSH_INTERVAL:
                self._flush()
            return True, effects
        self._finish(outcome[0], outcome[1])
        return True, effects

    def undo(self):
        """Undo only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if not self._can_undo or not self.history:
            return False, "只能悔棋上一手（当前没有可悔的棋）"
        record = self.history.pop()
        self.revert_move(record)
        self.current_player = record.player
        self._can_undo = False
        self._log("undo", f"{record.player.name} 悔棋，撤销 {record.text}")
        self._flush()
        return True, f"已悔棋，撤销 {record.player.name} 的 {record.text}"

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束"
        loser = player if player is not None else self.current_player
        winner = self.opponent_of(loser)
        self._finish(winner, f"{loser.name}认输")
        return True, f"{loser.name} 认输，{winner.name} 获胜"

    def suspend(self):
        if self.started and not self.finished:
            self._log("suspend", "退出系统，保存对局进度")
            self._flush()
        self.suspended = True

    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = int(time.time())
        self._log("finish", reason)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.history),
                self.move_sequence_text(),
                reason,
            )
        self._write_logs()
        self._unflushed = 0

    # ------------------------------------------------------------ interactive loop
    def prompt_text(self):
        return f"[{self.current_player.name}] 请输入走法（输入 undo 悔棋 / forfeit 认输 / exit 保存退出）: "

    def run(self, input_func=input, output_func=print):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if not self.started:
            self.start()
        output_func(self.render())
        while not self.finished:
            try:
                raw = input_func(self.prompt_text())
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                output_func("对局已保存，可通过【继续对局】恢复。")
                return "suspended"
            cmd = raw.strip()
            lower = cmd.lower()
            if not cmd:
                continue
            if lower in ("exit", "quit", "q", "save", "退出", "保存"):
                self.suspend()
                output_func("对局已保存，可通过【继续对局】恢复。")
                return "suspended"
            if lower in ("undo", "悔棋"):
                ok, msg = self.undo()
                output_func(msg)
                if ok:
                    output_func(self.render())
                continue
            if lower in ("forfeit", "resign", "认输"):
                _, msg = self.forfeit()
                output_func(msg)
                break
            extra = self.handle_extra_command(lower)
            if extra is not None:
                output_func(extra)
                continue
            ok, msg = self.submit_move(cmd)
            if not ok:
                output_func(f"输入错误: {msg}")
                continue
            output_func(self.render())
            if msg:
                output_func(msg)
        output_func(f"对局结束：{self.result_text()}")
        return "finished"
