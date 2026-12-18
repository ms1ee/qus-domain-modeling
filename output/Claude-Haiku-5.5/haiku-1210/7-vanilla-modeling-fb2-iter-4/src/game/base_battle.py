"""Shared battle engine: move records, caching, undo, forfeit, persistence and the interactive loop."""

import time

CACHE_INTERVAL = 5

HELP_COMMON = (
    "命令：undo/悔棋 撤销最后一步 | forfeit/认输 | tip/提示 | review/回顾 | "
    "exit/保存退出 | help/帮助"
)

RESULT_TEXT = {
    "five_in_row": "五连获胜",
    "checkmate": "将死获胜",
    "stalemate": "困毙获胜",
    "forfeit": "对方认输",
    "draw": "和棋",
}


class BaseBattle:
    """Common behaviour for all two-player board games."""

    CACHE_INTERVAL = CACHE_INTERVAL
    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.moves = []
        self._pending = []
        self.last_cached_move_index = 0
        self.status = "not_started"
        self.ended = False
        self.winner = None
        self.result_type = None
        self.start_time = None
        self.end_time = None
        self.last_flush_time = None
        self._undo_used = False

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def player_by_id(self, player_id):
        for player in (self.player1, self.player2):
            if player.player_id == player_id:
                return player
        return None

    def opponent_of(self, player):
        if player.player_id == self.player1.player_id:
            return self.player2
        return self.player1

    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def _style(self):
        if self.config is None:
            return "standard"
        return self.config.board_display_style

    def log(self, operation, details):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, details)

    def _set_result(self, winner, result_type):
        self.winner = winner
        self.result_type = result_type
        self.ended = True

    def result_text(self):
        if self.winner is None:
            return "对局结束：和棋。"
        return f"对局结束！胜者：{self.winner.name}（{RESULT_TEXT.get(self.result_type, self.result_type)}）"

    # ------------------------------------------------------------------
    # hooks implemented by subclasses
    # ------------------------------------------------------------------
    def _reset_board(self):
        raise NotImplementedError

    def _attempt_move(self, text):
        """Returns (ok, message, record). On success the board is already updated."""
        raise NotImplementedError

    def _after_move(self, record):
        """Checks game-end conditions after a move; may call _set_result. Returns a message."""
        raise NotImplementedError

    def _revert_board(self, record):
        raise NotImplementedError

    def _replay_record(self, record):
        """Applies a stored move (no validation) and returns the enriched record."""
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def side_label(self):
        return ""

    def get_tip(self):
        return "本游戏暂不提供提示。"

    def review_recent_moves(self):
        return "本游戏暂不支持回顾功能。"

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.status = "in_progress"
        self.log("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id):
        row = self.db.get_game(game_id)
        if row is None:
            raise ValueError(f"对局 {game_id} 不存在。")
        if row["game_type"] != self.GAME_TYPE:
            raise ValueError("对局类型不匹配。")
        self.game_id = game_id
        self.start_time = row["start_time"]
        self.end_time = None
        self.winner = None
        self.result_type = None
        self.ended = False
        self._reset_board()
        self.moves = []
        for mrow in self.db.get_moves(game_id):
            self.moves.append(self._replay_record(dict(mrow)))
        self._pending = []
        self.last_cached_move_index = len(self.moves)
        self.status = "in_progress"
        self._undo_used = False
        if self.moves:
            self._after_move(self.moves[-1])
        if self.ended:
            self.finish()
        else:
            self.log("resume", f"恢复对局，已有 {len(self.moves)} 步")
        return self

    def flush(self):
        """Writes cached (pending) moves to the database."""
        if self.game_id is None or not self._pending:
            return
        self.db.save_moves(self.game_id, self._pending)
        self.last_cached_move_index = len(self.moves)
        self.db.update_game_progress(self.game_id, len(self.moves), self.last_cached_move_index)
        self._pending = []
        self.last_flush_time = time.time()

    def finish(self):
        if self.status == "finished":
            return
        if self.game_id is None:
            self.status = "finished"
            self.ended = True
            return
        self.flush()
        self.end_time = time.time()
        winner_id = self.winner.player_id if self.winner is not None else None
        sequence = " ".join(r["coordinate"] for r in self.moves)
        self.db.finish_game(self.game_id, winner_id, self.end_time, len(self.moves), sequence)
        self.db.set_result_type(self.game_id, self.result_type or "draw")
        self.status = "finished"
        self.ended = True
        self.log("finish", f"结果={self.result_type or 'draw'} 总步数={len(self.moves)}")

    def suspend(self):
        """Saves the battle so it can be resumed later."""
        if self.game_id is None or self.ended:
            return
        self.flush()
        self.log("suspend", f"保存对局，共 {len(self.moves)} 步")

    # ------------------------------------------------------------------
    # player actions
    # ------------------------------------------------------------------
    def make_move(self, text):
        if self.ended:
            return False, "对局已结束，无法继续落子。"
        if self.game_id is None:
            self.start()
        mover = self.current_player()
        ok, message, record = self._attempt_move(text)
        if not ok:
            return False, message
        record["move_index"] = len(self.moves) + 1
        record["player_id"] = mover.player_id
        record["timestamp"] = time.time()
        self.moves.append(record)
        self._pending.append(record)
        self._undo_used = False
        end_message = self._after_move(record) or ""
        if self.ended or len(self.moves) % self.CACHE_INTERVAL == 0:
            self.flush()
        text_out = f"{mover.name} 落子 {record['coordinate']}"
        if end_message:
            text_out += f" {end_message}"
        if self.ended:
            self.finish()
            text_out += f" {self.result_text()}"
        return True, text_out

    def undo(self):
        if self.ended:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "当前没有可以悔的棋。"
        if self._undo_used:
            return False, "只能悔最后一步棋，且不能连续悔棋。"
        record = self.moves.pop()
        self._revert_board(record)
        if self._pending and self._pending[-1] is record:
            self._pending.pop()
        elif self.game_id is not None:
            self.db.delete_moves_from(self.game_id, record["move_index"])
            self.last_cached_move_index = min(self.last_cached_move_index, len(self.moves))
        if self.game_id is not None:
            self.db.update_game_progress(self.game_id, len(self.moves), self.last_cached_move_index)
        self._undo_used = True
        self.log("undo", f"撤销第 {record['move_index']} 步 {record['coordinate']}")
        return True, f"已撤销第 {record['move_index']} 步（{record['coordinate']}）。"

    def forfeit(self):
        if self.ended:
            return False, "对局已结束。"
        if self.game_id is None:
            self.start()
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._set_result(winner, "forfeit")
        self.log("forfeit", f"{loser.name} 认输")
        self.finish()
        return True, f"{loser.name} 认输。{self.result_text()}"

    # ------------------------------------------------------------------
    # interactive loop
    # ------------------------------------------------------------------
    def show_status(self):
        print(self.render_board())
        if self.ended:
            return
        current = self.current_player()
        print(f"当前回合：{current.name}（{self.side_label()}）")
        if self.moves:
            last = self.moves[-1]
            print(f"上一步：第 {last['move_index']} 步 {last['coordinate']}")

    def play(self):
        if self.game_id is None:
            self.start()
        print(f"\n===== {self.GAME_NAME} 对局 #{self.game_id}："
              f"{self.player1.name}（先手） vs {self.player2.name} =====")
        print(HELP_COMMON)
        while not self.ended:
            self.show_status()
            try:
                raw = input(f"[{self.current_player().name}] 请输入走法或命令: ")
            except EOFError:
                self.suspend()
                print("\n输入结束，对局已保存。")
                return
            command = raw.strip().lower()
            if not command:
                continue
            if command in ("exit", "quit", "退出", "save", "保存"):
                self.suspend()
                print("对局已保存，可在“继续对局”中恢复。")
                return
            if command in ("undo", "悔棋"):
                _, message = self.undo()
            elif command in ("forfeit", "认输"):
                _, message = self.forfeit()
            elif command in ("help", "帮助"):
                message = HELP_COMMON
            elif command in ("tip", "提示"):
                message = self.get_tip()
            elif command in ("review", "回顾"):
                message = self.review_recent_moves()
            else:
                _, message = self.make_move(raw)
            print(message)
        self.show_status()
        print(self.result_text())
