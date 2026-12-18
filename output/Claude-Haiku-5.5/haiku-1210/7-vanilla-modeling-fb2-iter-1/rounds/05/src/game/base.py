"""Shared battle lifecycle used by every board game."""

import time

CACHE_FLUSH_INTERVAL = 5
RESULT_WIN = "win"
RESULT_DRAW = "draw"
RESULT_FORFEIT = "forfeit"

RESULT_TEXT = {
    "win": "五连获胜",
    "checkmate": "将死",
    "stalemate": "困毙",
    "forfeit": "认输",
    "draw": "和棋",
}

EXIT_COMMANDS = ("quit", "exit", "menu", "退出", "返回")
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
HELP_COMMANDS = ("help", "帮助", "?")


class BattleBase:
    """Common state machine: move list, undo, forfeit, cache flush and result recording."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_LABELS = ("先手", "后手")
    CACHE_INTERVAL = CACHE_FLUSH_INTERVAL

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config_manager = config_manager

        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.move_tokens = []
        self.move_times = []
        self.undo_count = 0
        self.forfeited = False
        self.finished = False
        self.winner_index = None
        self.result = None
        self.operation_logs = []
        self.last_flush_time = None

        self._pending_moves = 0
        self._can_undo = False
        self._last_snapshot = None

    # ------------------------------------------------------------------
    # basic state helpers
    # ------------------------------------------------------------------
    @property
    def players(self):
        return (self.player1, self.player2)

    def side_to_move(self):
        """0 for the first mover (player1), 1 for the second mover."""
        return len(self.move_tokens) % 2

    def current_player(self):
        return self.players[self.side_to_move()]

    def winner_player(self):
        if self.winner_index is None:
            return None
        return self.players[self.winner_index]

    def move_sequence(self):
        return ";".join(self.move_tokens)

    def _log(self, operation_type, details):
        timestamp = time.time()
        self.operation_logs.append((operation_type, timestamp, details))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, timestamp, details)

    # ------------------------------------------------------------------
    # hooks for subclasses
    # ------------------------------------------------------------------
    def render_board(self, style="standard"):
        raise NotImplementedError

    def _apply_move(self, text):
        """Validate and apply a move to the board. Returns (canonical_token or None, info_or_error)."""
        raise NotImplementedError

    def _evaluate_end(self):
        """Return None if the game continues, else (winner_index_or_None, result_text)."""
        raise NotImplementedError

    def _snapshot(self):
        raise NotImplementedError

    def _restore(self, snapshot):
        raise NotImplementedError

    def handle_command(self, lowered, output_func):
        """Handle game specific commands. Returns True when the command was consumed."""
        return False

    def help_text(self):
        return (
            "命令: 直接输入走法 | undo/悔棋 撤销上一步(仅一次) | forfeit/认输 | "
            "quit/退出 暂存并返回菜单 | help/帮助"
        )

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self):
        """Create the battle record (idempotent)."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE,
                self.player1.player_id,
                self.player2.player_id,
                self.start_time,
            )
            self._log("start", f"{self.player1.player_id} vs {self.player2.player_id}")
        return self.game_id

    def restore(self, record):
        """Rebuild the board from a stored unfinished battle record (data recovery)."""
        self.game_id = record["battle_id"]
        self.start_time = record["start_time"]
        tokens = [
            token
            for token in (record.get("key_move_sequence") or "").split(";")
            if token
        ]
        self.move_tokens = []
        self.move_times = []
        for token in tokens:
            played, _ = self._apply_move(token)
            if played is None:
                raise ValueError(f"无法恢复走法: {token}")
            self.move_tokens.append(played)
            self.move_times.append(self.start_time)
        self._pending_moves = 0
        self._can_undo = False
        self._last_snapshot = None

    def _record_token(self, token):
        self.move_tokens.append(token)
        self.move_times.append(time.time())

    def make_move(self, text):
        """Attempt a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束。"
        self.start()
        snapshot = self._snapshot()
        token, info = self._apply_move(text)
        if token is None:
            return False, info
        self._last_snapshot = snapshot
        self._record_token(token)
        self._can_undo = True
        self._pending_moves += 1
        if self._pending_moves >= self.CACHE_INTERVAL:
            self.flush_progress()
        outcome = self._evaluate_end()
        if outcome is not None:
            winner_index, result = outcome
            self._finish(winner_index, result)
        return True, info

    def undo(self):
        """Undo only the most recent move, and only once in a row."""
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self._can_undo or not self.move_tokens or self._last_snapshot is None:
            return False, "只能撤销最近一步棋，且每步只能撤销一次。"
        self._restore(self._last_snapshot)
        token = self.move_tokens.pop()
        self.move_times.pop()
        self.undo_count += 1
        self._can_undo = False
        self._last_snapshot = None
        self._log("undo", f"撤销走法 {token}")
        self.flush_progress()
        return True, f"已撤销走法 {token}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        self.start()
        loser = self.side_to_move()
        self.forfeited = True
        self._log("forfeit", f"{self.players[loser].player_id} 认输")
        self._finish(1 - loser, RESULT_FORFEIT)
        return True, f"{self.players[loser].name} 认输。"

    def flush_progress(self):
        """Persist the in-memory move list (cache flush)."""
        if self.game_id is None or self.finished:
            return
        self.db.update_game_progress(self.game_id, len(self.move_tokens), self.move_sequence())
        self._pending_moves = 0
        self.last_flush_time = time.time()

    def _finish(self, winner_index, result):
        self.end_time = time.time()
        self.finished = True
        self.winner_index = winner_index
        self.result = result
        winner_id = None if winner_index is None else self.players[winner_index].player_id
        self._log("finish", f"result={result}, winner={winner_id}")
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner_id,
                self.end_time,
                len(self.move_tokens),
                self.move_sequence(),
                result=result,
            )

    def suspend(self):
        """Save the unfinished battle so it can be continued later."""
        self.flush_progress()
        if self.game_id is not None and not self.finished:
            self._log("suspend", f"moves={len(self.move_tokens)}")
        return "suspended"

    def _result_message(self):
        winner = self.winner_player()
        if winner is None:
            return "对局结束：和棋。"
        return f"对局结束：{winner.name} 获胜（{RESULT_TEXT.get(self.result, self.result)}）。"

    def status_text(self):
        player = self.current_player()
        label = self.SIDE_LABELS[self.side_to_move()]
        return (
            f"第 {len(self.move_tokens) + 1} 手 | 轮到: {player.name}（{label}）"
            f" | 已悔棋: {self.undo_count} 次"
        )

    def prompt_text(self):
        return f"{self.current_player().name}> "

    # ------------------------------------------------------------------
    # interactive loop
    # ------------------------------------------------------------------
    def run(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.start()
        output_func(
            f"=== {self.GAME_NAME} | 先手: {self.player1.name} | 后手: {self.player2.name} ==="
        )
        output_func(self.help_text())
        while not self.finished:
            output_func(self.render_board(self.config_manager.display_style))
            output_func(self.status_text())
            try:
                raw = input_func(self.prompt_text())
            except (EOFError, KeyboardInterrupt):
                output_func("")
                output_func("对局已暂存，可通过“继续对局”恢复。")
                return self.suspend()

            command = (raw or "").strip()
            if not command:
                output_func("请输入走法或命令（输入 help 查看帮助）。")
                continue
            lowered = command.lower()
            if lowered in EXIT_COMMANDS:
                output_func("对局已暂存，返回主菜单。")
                return self.suspend()
            if lowered in UNDO_COMMANDS:
                _, message = self.undo()
                output_func(message)
            elif lowered in FORFEIT_COMMANDS:
                _, message = self.forfeit()
                output_func(message)
            elif lowered in HELP_COMMANDS:
                output_func(self.help_text())
            elif self.handle_command(lowered, output_func):
                continue
            else:
                _, message = self.make_move(command)
                if message:
                    output_func(message)

        output_func(self.render_board(self.config_manager.display_style))
        output_func(self._result_message())
        return "finished"
