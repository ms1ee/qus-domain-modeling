"""Shared battle session logic used by every board game.

Sides are indexed 0 (player1, moves first) and 1 (player2).
Subclasses implement the game-specific hooks.
"""

import time

FLUSH_INTERVAL = 5


class BattleBase:
    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_LABELS = ("先手", "后手")

    def __init__(self, player1, player2, db_manager, config_manager=None):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.battle_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []              # list of (token, undo_info, mover_side)
        self.current_side = 0
        self.can_undo = False
        self.finished = False
        self.winner_side = None
        self.result = None
        self.flush_interval = FLUSH_INTERVAL
        self.cached_moves = 0
        self.last_flush_time = None

    # ----- helpers -----
    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    def side_label(self, side):
        return f"{self.player_for_side(side).name}({self.SIDE_LABELS[side]})"

    def board_style(self):
        return self.config.get_board_style() if self.config is not None else "standard"

    def move_sequence(self):
        return " ".join(token for token, _, _ in self.moves)

    def _log(self, operation_type, detail):
        if self.battle_id is not None:
            self.db.add_operation_log(self.battle_id, operation_type, time.time(), detail)

    # ----- lifecycle -----
    def start(self):
        if self.battle_id is not None:
            return
        self.start_time = time.time()
        self.battle_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
            board_style=self.board_style(),
        )
        self.db.set_system_state(True, self.battle_id)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        self.last_flush_time = time.time()

    def restore(self, battle_id, start_time, tokens):
        """Rebuild an unfinished battle from its stored move tokens (used by Continue Battle)."""
        self.battle_id = battle_id
        self.start_time = start_time
        self.last_flush_time = time.time()
        for token in tokens:
            if not self._is_legal_token(token):
                raise ValueError(f"无法恢复的走法: {token}")
            self._commit_move(token)
        self.cached_moves = 0
        self.db.set_system_state(True, self.battle_id)

    def flush(self):
        """Write the cached move sequence to the database."""
        if self.battle_id is None or self.finished:
            return
        self.db.update_battle_progress(self.battle_id, len(self.moves), self.move_sequence())
        self.cached_moves = 0
        self.last_flush_time = time.time()

    def suspend(self, reason):
        """Persist progress for an unfinished battle so it can be resumed later."""
        if self.battle_id is None or self.finished:
            return
        self.flush()
        self._log("suspend", reason)
        self.db.set_system_state(True, self.battle_id)

    def _commit_move(self, token):
        mover = self.current_side
        undo = self._apply_token(token)
        self.moves.append((token, undo, mover))
        self.current_side = 1 - mover
        self.can_undo = True
        return mover

    def undo_last(self):
        """Undo only the most recent move (once)."""
        if self.finished or not self.moves or not self.can_undo:
            return False
        token, undo, mover = self.moves.pop()
        self._revert_move(undo)
        self.current_side = mover
        self.can_undo = False
        self._log("undo", f"撤销 {self.SIDE_LABELS[mover]} 的走法 {token}")
        self.flush()
        return True

    def forfeit(self, side):
        if self.finished:
            return
        self._log("forfeit", f"{self.SIDE_LABELS[side]} 认输")
        self._finish(1 - side, "forfeit")

    def _finish(self, winner_side, result):
        self.finished = True
        self.winner_side = winner_side
        self.result = result
        self.end_time = time.time()
        if self.battle_id is not None:
            winner_id = self.player_for_side(winner_side).player_id if winner_side is not None else None
            self.db.finish_game(
                self.battle_id,
                winner_id,
                self.end_time,
                len(self.moves),
                self.move_sequence(),
                result=result if winner_side is not None else "draw",
            )
            self._log("end", f"结果: {result}")

    def _after_move(self, mover):
        outcome = self._evaluate_end(mover)
        if outcome is not None:
            winner, result = outcome
            self._finish(winner, result)

    def result_message(self):
        if self.winner_side is None:
            return "对局结束：和棋。"
        winner = self.player_for_side(self.winner_side).name
        if self.result == "forfeit":
            return f"对局结束：{winner} 获胜（对方认输）。"
        if self.result == "checkmate":
            return f"对局结束：{winner} 获胜（将死）。"
        if self.result == "stalemate":
            return f"对局结束：{winner} 获胜（对方无子可动，困毙）。"
        return f"对局结束：{winner} 获胜。"

    # ----- main loop -----
    def play(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        try:
            self.start()
            output_func(f"=== {self.GAME_NAME} | 对局编号 {self.battle_id} ===")
            output_func(self.help_text())
            while not self.finished:
                output_func(self.render())
                output_func(f"当前轮到: {self.side_label(self.current_side)}，第 {len(self.moves) + 1} 手")
                try:
                    text = input_func("请输入走法或命令 > ")
                except (EOFError, KeyboardInterrupt):
                    self.suspend("输入中断，异常退出")
                    output_func("\n对局已自动保存，可通过“继续对局”恢复。")
                    return "suspended"
                command = (text or "").strip().lower()
                if not command:
                    continue
                if command in ("help", "?"):
                    output_func(self.help_text())
                    continue
                if command in ("save", "quit", "exit"):
                    self.suspend("玩家主动暂停")
                    output_func("对局已保存，可通过“继续对局”恢复。")
                    return "suspended"
                if command == "undo":
                    if self.undo_last():
                        output_func("已撤销上一手。")
                    else:
                        output_func("无法撤销：只能撤销上一手，且只能撤销一次。")
                    continue
                if command in ("forfeit", "giveup"):
                    self.forfeit(self.current_side)
                    continue
                if command == "tip":
                    output_func(self.tip_text())
                    continue
                token = self.parse_move(text)
                if token is None:
                    output_func("坐标格式错误，请重新输入（输入 help 查看示例）。")
                    continue
                if not self._is_legal_token(token):
                    output_func("非法走法：该走法不符合规则，请重新输入。")
                    continue
                mover = self._commit_move(token)
                self._log("move", f"{self.SIDE_LABELS[mover]} {token}")
                self.cached_moves += 1
                if self.cached_moves >= self.flush_interval:
                    self.flush()
                warning = self.warning_after_move(token)
                if warning:
                    output_func(warning)
                self._after_move(mover)
            output_func(self.result_message())
            return "finished"
        except Exception:
            self.suspend("程序异常中断")
            raise

    # ----- hooks for subclasses -----
    def help_text(self):
        return "输入 help 查看帮助，save 保存并退出，undo 撤销上一手，forfeit 认输。"

    def tip_text(self):
        return "本游戏不提供提示。"

    def warning_after_move(self, token):
        return None

    def render(self):
        raise NotImplementedError

    def parse_move(self, text):
        raise NotImplementedError

    def _is_legal_token(self, token):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _revert_move(self, undo):
        raise NotImplementedError

    def _evaluate_end(self, mover):
        """Return (winner_side or None, result_text) when the game ends, otherwise None."""
        raise NotImplementedError
