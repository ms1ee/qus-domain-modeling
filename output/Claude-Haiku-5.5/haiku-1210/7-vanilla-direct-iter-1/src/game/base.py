"""Shared game loop, persistence (5-move caching), undo and replay logic for board games."""

import time

HELP_TEXT = (
    "可用指令: <坐标> 落子/走子 | undo 撤销上一步 | tip 提示 | log 操作日志 | "
    "forfeit 认输 | quit 保存并退出 | help 帮助"
)


class BaseGame:
    """Common behaviour shared by every board game."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SAVE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.moves = []
        self.operation_log = []
        self.current_side = 0  # 0 -> player1, 1 -> player2
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.winner = None
        self.finished = False
        self.result_reason = ""

    # ------------------------------------------------------------------
    # player / state helpers
    # ------------------------------------------------------------------
    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.player1 if self.current_side == 0 else self.player2

    def opponent_player(self):
        return self.player2 if self.current_side == 0 else self.player1

    def _log(self, message):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append(f"[{stamp}] {message}")

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _describe_players(self):
        return f"{self.player1.name} vs {self.player2.name}"

    # ------------------------------------------------------------------
    # hooks implemented by subclasses
    # ------------------------------------------------------------------
    def _render_board(self):
        raise NotImplementedError

    def _execute_move(self, text):
        """Apply a move written as text. Return None on success or an error message."""
        raise NotImplementedError

    def _undo_last(self):
        """Undo only the last move. Return None on success or an error message."""
        raise NotImplementedError

    def _show_tip(self):
        print("该游戏暂不提供提示功能。")

    # ------------------------------------------------------------------
    # persistence
    # ------------------------------------------------------------------
    def start_record(self):
        if self.game_id is not None or self.db_manager is None:
            return self.game_id
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE,
            self.player1.player_id,
            self.player2.player_id,
            self.start_time,
        )
        return self.game_id

    def sync_progress(self, force=False):
        """Cache progress every SAVE_INTERVAL moves, or immediately when forced."""
        if self.game_id is None or self.db_manager is None:
            return
        count = len(self.moves)
        if not force and (count == 0 or count % self.SAVE_INTERVAL != 0):
            return
        self.db_manager.update_game_progress(self.game_id, count, self.moves)

    def resume_from_record(self, record):
        """Restore an unfinished battle from its stored move sequence."""
        self.game_id = record["game_id"]
        self.start_time = record["start_time"]
        tokens = (record.get("move_sequence") or "").split()
        self.replay(tokens)
        self._log("从存档恢复对局")

    def replay(self, tokens):
        for index, token in enumerate(tokens, 1):
            if self.finished:
                raise ValueError("存档中的走法在对局结束后仍然存在")
            error = self._execute_move(token)
            if error:
                raise ValueError(f"第 {index} 步 '{token}' 无效: {error}")

    # ------------------------------------------------------------------
    # game control
    # ------------------------------------------------------------------
    def _finish(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = int(time.time())
        if winner is not None:
            self._log(f"对局结束: {reason}, 胜者 {winner.name}")
        else:
            self._log(f"对局结束: {reason}")
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                self.end_time,
                len(self.moves),
                self.moves,
                reason,
            )

    def undo(self):
        error = self._undo_last()
        if error is None:
            self.sync_progress(force=True)
        return error

    def forfeit(self):
        self._finish(self.opponent_player(), "forfeit")

    def _suspend(self):
        self.sync_progress(force=True)
        print("对局已暂停并保存，可通过 Continue Battle 继续。")

    def _print_log(self):
        if not self.operation_log:
            print("暂无操作日志。")
            return
        for entry in self.operation_log:
            print(entry)

    def run(self):
        """Interactive loop. Returns the winning Player, or None (draw or suspended)."""
        if self.finished:
            return self.winner
        self.start_record()
        print(f"\n=== {self.GAME_NAME} ===")
        print(f"对局双方: {self._describe_players()}")
        print(HELP_TEXT)
        try:
            while not self.finished:
                print(self._render_board())
                player = self.current_player()
                text = input(f"[{player.name}] 请输入指令 > ").strip()
                if not text:
                    continue
                command = text.lower()
                if command in ("quit", "exit", "pause"):
                    self._suspend()
                    return None
                if command == "help":
                    print(HELP_TEXT)
                    continue
                if command == "log":
                    self._print_log()
                    continue
                if command == "undo":
                    error = self.undo()
                    if error:
                        print(f"错误: {error}")
                    continue
                if command == "forfeit":
                    self.forfeit()
                    break
                if command == "tip":
                    self._show_tip()
                    continue
                error = self._execute_move(text)
                if error:
                    print(f"错误: {error}")
                    continue
                self.sync_progress()
        except (EOFError, KeyboardInterrupt):
            print()
            self._suspend()
            return None
        print(self._render_board())
        self.sync_progress(force=True)
        return self.winner
