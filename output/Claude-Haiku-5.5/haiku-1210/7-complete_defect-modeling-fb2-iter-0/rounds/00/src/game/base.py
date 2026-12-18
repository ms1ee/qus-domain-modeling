"""Shared battle-session lifecycle for all board games."""
import time

from data.database import STATUS_IN_PROGRESS
from data.recorder import BattleRecorder


class BattleSession:
    """Common state and persistence handling. Subclasses implement the board rules.

    Subclass hooks:
      _build_entry(...)            -> move entry dict for a legal move (no mutation)
      _entry_from_coordinate(text) -> move entry dict parsed from stored text, or None
      _apply_entry(entry)          -> mutate board for an entry
      _revert_entry(entry)         -> reverse the mutation of an entry
    """

    game_type = None

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.recorder = None
        self.history = []
        self.finished = False
        self.winner = None
        self.suspended = False
        self.start_time = None
        self.last_move_undoable = False

    @property
    def current_player(self):
        return self.player1 if len(self.history) % 2 == 0 else self.player2

    def _opponent(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _log(self, operation_type, content):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, content, time.time())

    def _begin_record(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
        self.recorder = BattleRecorder(self.db, self.game_id)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id):
        """Restores an unfinished battle from the database by replaying its moves."""
        row = self.db.get_game(game_id)
        if row is None:
            raise ValueError("对局不存在")
        if row["status"] != STATUS_IN_PROGRESS:
            raise ValueError("该对局已经结束")
        if row["game_type"] != self.game_type:
            raise ValueError("对局类型不匹配")
        if (row["player1_id"] != self.player1.player_id
                or row["player2_id"] != self.player2.player_id):
            raise ValueError("玩家与对局记录不匹配")
        moves = self.db.get_moves(game_id)
        self.game_id = game_id
        self.start_time = row["start_time"]
        self.recorder = BattleRecorder(self.db, game_id, initial_moves=len(moves))
        self.history = []
        for move_number, _player_id, coordinate in moves:
            entry = self._entry_from_coordinate(coordinate)
            if entry is None:
                raise ValueError(f"第 {move_number} 步记录无效：{coordinate}")
            self._apply_entry(entry)
            self.history.append(entry)
        self.last_move_undoable = False
        self.suspended = False
        self._log("resume", f"恢复对局，已有 {len(moves)} 手")

    def _commit_move(self, entry):
        self._apply_entry(entry)
        self.history.append(entry)
        if self.recorder is not None:
            self.recorder.record_move(len(self.history), entry["player_id"], entry["coord"])
        self.last_move_undoable = True
        self._log("move", f"{entry['player_name']} 走子 {entry['coord']}")

    def undo(self):
        """Undoes only the last move."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可以悔的棋。"
        if not self.last_move_undoable:
            return False, "只能悔棋最后一步。"
        entry = self.history.pop()
        self._revert_entry(entry)
        if self.recorder is not None:
            self.recorder.undo_last()
        self.last_move_undoable = False
        self._log("undo", f"撤销 {entry['coord']}")
        return True, f"已悔棋，撤销了 {entry['coord']}。"

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_player
        self._log("forfeit", f"{loser.name} 认输")
        self._finish(self._opponent(loser))
        return True

    def _move_sequence(self):
        return " ".join(entry["coord"] for entry in self.history)

    def _finish(self, winner):
        if self.finished:
            return
        self.finished = True
        self.winner = winner
        if self.recorder is not None:
            self.recorder.flush()
        if self.game_id is not None:
            winner_id = winner.player_id if winner is not None else None
            self.db.finish_game(self.game_id, winner_id, time.time(),
                                len(self.history), self._move_sequence())
            self._log("finish", self.result_text())

    def _suspend(self):
        """Persists pending moves so the battle can be continued later."""
        if self.finished or self.game_id is None:
            return
        if self.recorder is not None:
            self.recorder.flush()
        self.suspended = True
        self._log("suspend", f"暂存对局，已有 {len(self.history)} 手")

    def result_text(self):
        if not self.finished:
            return "对局未结束"
        if self.winner is None:
            return "平局"
        return f"{self.winner.name} 获胜"

    # ----- subclass hooks -----
    def _entry_from_coordinate(self, coordinate):
        raise NotImplementedError

    def _apply_entry(self, entry):
        raise NotImplementedError

    def _revert_entry(self, entry):
        raise NotImplementedError
