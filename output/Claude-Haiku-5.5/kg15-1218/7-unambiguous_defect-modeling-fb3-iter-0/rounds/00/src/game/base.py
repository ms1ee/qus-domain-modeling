"""Shared battle lifecycle: records, caching every 5 moves, undo, forfeit, command loop."""

import time

FLUSH_INTERVAL = 5
SUSPEND = "suspend"


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    HELP_TEXT = (
        "指令: 直接输入走法落子 | undo/悔棋 (仅可悔最后一步) | forfeit/认输 | "
        "save/退出 (保存并返回主菜单) | help/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = self._create_board()
        self.game_id = None
        self.start_time = None
        self.history = []      # list of (notation, undo_info, mover_index)
        self.pending = []      # notations not yet flushed to the recovery cache
        self.can_undo = False
        self.finished = False
        self.winner = None
        self.result_reason = ""

    # ----- hooks for subclasses -----
    def _create_board(self):
        raise NotImplementedError

    def render(self):
        raise NotImplementedError

    def _parse_move(self, text):
        """Return (error_message, payload). error_message is None when valid."""
        raise NotImplementedError

    def _apply(self, payload):
        """Mutate the board. Return (notation, undo_info)."""
        raise NotImplementedError

    def _revert(self, undo_info):
        raise NotImplementedError

    def _check_outcome(self, payload, mover):
        """Return None to continue, or (winner_index or None, reason)."""
        return None

    def _extra_command(self, cmd):
        return False

    def _side_label(self, index):
        return f"玩家{index}"

    def _display_style(self):
        if self.config is not None:
            return self.config.get_display_style()
        return "standard"

    # ----- state helpers -----
    def current_index(self):
        return 1 if len(self.history) % 2 == 0 else 2

    def player_by_index(self, index):
        return self.player1 if index == 1 else self.player2

    def current_player(self):
        return self.player_by_index(self.current_index())

    def move_sequence(self):
        return " ".join(entry[0] for entry in self.history)

    # ----- persistence -----
    def start_record(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.add_operation_log(
            self.game_id, None, "start", f"{self.player1.name} vs {self.player2.name}"
        )

    def restore_from_sequence(self, game_id, start_time, move_sequence):
        """Rebuild the board from a stored move sequence (crash recovery)."""
        self.game_id = game_id
        self.start_time = start_time
        restored = 0
        for token in (move_sequence or "").split():
            error, payload = self._parse_move(token)
            if error:
                break
            mover = self.current_index()
            notation, undo_info = self._apply(payload)
            self.history.append((notation, undo_info, mover))
            restored += 1
        self.can_undo = False
        self.pending = []
        return restored

    def _save_progress(self):
        if self.game_id is None:
            return
        self.db.update_game_progress(self.game_id, len(self.history), self.move_sequence())

    def flush(self):
        """Write the full move sequence and the pending-move recovery cache."""
        if self.game_id is None:
            return
        self._save_progress()
        if self.pending:
            self.db.save_recovery_cache(
                self.game_id, " ".join(self.pending), len(self.pending), time.time()
            )
            self.pending = []

    def _record_move(self, payload):
        mover = self.current_index()
        notation, undo_info = self._apply(payload)
        self.history.append((notation, undo_info, mover))
        self.pending.append(notation)
        self.can_undo = True
        self.db.add_operation_log(
            self.game_id, self.player_by_index(mover).player_id, "move", notation
        )
        if len(self.pending) >= FLUSH_INTERVAL:
            self.flush()
        return notation, mover

    # ----- operations -----
    def undo(self):
        if self.finished:
            return
        if not self.history:
            print("当前没有可悔的棋。")
            return
        if not self.can_undo:
            print("只能悔最后一步棋。")
            return
        notation, undo_info, mover = self.history.pop()
        self._revert(undo_info)
        self.can_undo = False
        if self.pending and self.pending[-1] == notation:
            self.pending.pop()
        self._save_progress()
        self.db.add_operation_log(
            self.game_id, self.player_by_index(mover).player_id, "undo", notation
        )
        print(f"已悔棋: 撤销 {notation}")

    def forfeit(self):
        if self.finished:
            return
        loser_index = self.current_index()
        winner_index = 3 - loser_index
        self.db.add_operation_log(
            self.game_id, self.player_by_index(loser_index).player_id, "forfeit", ""
        )
        self._finish(winner_index, "认输")

    def suspend(self):
        if self.game_id is None:
            return
        self.flush()
        self.db.add_operation_log(self.game_id, None, "suspend", f"已走{len(self.history)}步")

    def _finish(self, winner_index, reason):
        self.flush()
        winner_id = self.player_by_index(winner_index).player_id if winner_index else None
        self.db.finish_game(
            self.game_id, winner_id, time.time(), len(self.history), self.move_sequence(), reason
        )
        self.db.add_operation_log(self.game_id, winner_id, "finish", reason)
        self.finished = True
        self.winner = self.player_by_index(winner_index) if winner_index else None
        self.result_reason = reason
        if self.winner is None:
            print(f"\n对局结束: 平局 ({reason})")
        else:
            print(f"\n对局结束: {self.winner.name} 获胜 ({reason})")

    # ----- command loop -----
    def run(self):
        """Interactive loop. Returns 'finished' or SUSPEND."""
        self.start_record()
        print(f"\n========== {self.GAME_NAME}: {self.player1.name} vs {self.player2.name} ==========")
        print(self.HELP_TEXT)
        try:
            while not self.finished:
                print(self.render())
                index = self.current_index()
                print(f"第{len(self.history) + 1}手 | 当前行棋: "
                      f"{self.current_player().name} ({self._side_label(index)})")
                text = input("请输入走法或指令: ").strip()
                if not text:
                    continue
                if self._process(text) == SUSPEND:
                    print("对局已保存，可在主菜单选择【继续对局】恢复。")
                    return SUSPEND
        except EOFError:
            self.suspend()
            return SUSPEND
        return "finished"

    def _process(self, text):
        cmd = text.lower()
        if cmd in ("help", "帮助", "?"):
            print(self.HELP_TEXT)
        elif cmd in ("undo", "悔棋"):
            self.undo()
        elif cmd in ("forfeit", "认输"):
            answer = input("确认认输? (y/n): ").strip().lower()
            if answer in ("y", "yes", "是", "确认"):
                self.forfeit()
        elif cmd in ("save", "quit", "退出", "保存退出"):
            self.suspend()
            return SUSPEND
        elif self._extra_command(cmd):
            pass
        else:
            self._try_move(text)
        return None

    def _try_move(self, text):
        error, payload = self._parse_move(text)
        if error:
            print(f"[错误] {error}")
            return
        notation, mover = self._record_move(payload)
        print(f"{self.player_by_index(mover).name} 走子: {notation}")
        outcome = self._check_outcome(payload, mover)
        if outcome is not None:
            winner_index, reason = outcome
            self._finish(winner_index, reason)
