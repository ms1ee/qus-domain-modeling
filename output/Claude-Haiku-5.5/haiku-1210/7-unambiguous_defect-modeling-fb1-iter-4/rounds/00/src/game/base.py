"""Shared battle-session logic: move caching, persistence, undo, forfeit and commands."""

import time

CACHE_INTERVAL = 5

COMMAND_ALIASES = {
    "undo": ("悔棋", "undo"),
    "forfeit": ("认输", "forfeit", "resign"),
    "exit": ("退出", "exit", "quit"),
    "abandon": ("放弃", "abandon"),
    "help": ("帮助", "help", "?"),
    "tip": ("提示", "tip"),
}


class MoveCache:
    """Buffers moves and signals when they should be flushed to storage."""

    def __init__(self, cache_interval=5):
        self.cache_interval = cache_interval
        self.pending_moves = []
        self.last_flush_time = None

    def add(self, token):
        self.pending_moves.append(token)
        return self.should_flush()

    def should_flush(self):
        return len(self.pending_moves) >= self.cache_interval

    def flush(self):
        flushed = list(self.pending_moves)
        self.pending_moves.clear()
        self.last_flush_time = time.time()
        return flushed


class BaseGame:
    """Common state and flow for a two-player battle."""

    GAME_TYPE = ""
    TITLE = ""
    MOVE_HINT = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.cache = MoveCache(CACHE_INTERVAL)
        self.undo_available = False
        self.finished = False
        self.abandoned = False
        self.winner = None
        self.result_reason = ""
        self.operation_log = []

    # ----- state helpers -----------------------------------------------------
    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def display_style(self):
        style = getattr(self.config, "display_style", None)
        return style if style else "standard"

    # ----- hooks for subclasses ---------------------------------------------
    def reset_board(self):
        raise NotImplementedError

    def _apply_token(self, token):
        raise NotImplementedError

    def _show(self):
        raise NotImplementedError

    def run(self):
        raise NotImplementedError

    # ----- session lifecycle -------------------------------------------------
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, tokens):
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("对局不存在")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self._replay(tokens)
        self.undo_available = False
        self._log("resume", f"恢复对局，已有 {len(self.moves)} 手")

    def _replay(self, tokens):
        self.reset_board()
        self.moves = []
        for token in tokens:
            if not self._apply_token(token):
                raise ValueError(f"无效走法: {token}")
            self.moves.append(token)

    def _record_move(self, token):
        self.moves.append(token)
        self.undo_available = True
        if self.cache.add(token):
            self.flush_progress()

    def flush_progress(self):
        if self.game_id is None:
            return
        self.cache.flush()
        self.db.update_game_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def undo_last_move(self):
        if not self.moves:
            print("当前没有可以悔的棋。")
            return False
        if not self.undo_available:
            print("只能悔棋一步，请先落子后再悔棋。")
            return False
        removed = self.moves[-1]
        self._replay(self.moves[:-1])
        self.undo_available = False
        self.flush_progress()
        self._log("undo", f"撤销 {removed}")
        print(f"已撤销上一手 {removed}。")
        return True

    def _finish_game(self, winner, reason):
        self.finished = True
        self.winner = winner
        self.result_reason = reason
        self.end_time = time.time()
        self.cache.pending_moves.clear()
        winner_id = winner.player_id if winner else None
        self.db.finish_game(self.game_id, winner_id, self.end_time,
                            len(self.moves), " ".join(self.moves), reason)
        self._log("finish", f"{reason}; winner={winner_id or 'draw'}")
        self._announce_result()

    def _announce_result(self):
        if self.winner:
            print(f"\n对局结束：{self.winner.name} 获胜（{self.result_reason}）。")
        else:
            print(f"\n对局结束：平局（{self.result_reason}）。")

    def _abandon(self):
        self.flush_progress()
        self.abandoned = True
        self.finished = True
        self.end_time = time.time()
        self.db.mark_abandoned(self.game_id, self.end_time)
        self._log("abandon", "玩家放弃对局")
        print("对局已放弃并记录。")

    def _suspend(self):
        self.flush_progress()
        self._log("suspend", "保存并退出")
        print("对局进度已保存，可在“继续对局”中恢复。")

    def _log(self, action, details=""):
        self.operation_log.append((time.time(), action, details))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action, details)

    # ----- input helpers -----------------------------------------------------
    def _read(self, prompt):
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            print()
            return None

    def _match_command(self, text):
        lowered = text.strip().lower()
        for command, aliases in COMMAND_ALIASES.items():
            if lowered in aliases:
                return command
        return None

    def _show_help(self):
        print(f"\n{self.TITLE} 操作说明：")
        print(f"  直接输入{self.MOVE_HINT}进行落子/走子")
        print("  悔棋 / undo     撤销上一手（只能悔一步）")
        print("  认输 / resign   认输，对方获胜")
        print("  放弃 / abandon  放弃本局（不计入胜负）")
        print("  退出 / exit     保存进度并返回主菜单")
        print("  帮助 / help     显示本说明")
