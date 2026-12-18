"""Shared battle session logic used by all board games."""
import time


class BattleCache:
    """Counts moves cached in memory; the cache is flushed every `interval` moves."""

    def __init__(self, interval=5):
        self.interval = max(1, int(interval))
        self.pending_move_count = 0

    def add_move(self):
        """Register a move; return True when the cache must be flushed."""
        self.pending_move_count += 1
        return self.pending_move_count >= self.interval

    def remove_move(self):
        if self.pending_move_count > 0:
            self.pending_move_count -= 1

    def clear(self):
        self.pending_move_count = 0


class BaseBattle:
    """Common battle state, persistence, undo/forfeit handling and the input loop."""

    GAME_TYPE = ""
    GAME_NAME = ""
    CACHE_INTERVAL = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.history = []
        self.last_move = None
        self.cache = BattleCache(self.CACHE_INTERVAL)
        self.finished = False
        self.winner = None
        self.victory_result = None
        self.operation_log = []

    # ------------------------------------------------------------ state helpers
    def current_player(self):
        return self.player1 if len(self.history) % 2 == 0 else self.player2

    def opponent_of(self, player):
        return self.player2 if player is self.player1 else self.player1

    def side_label(self, is_first):
        return "先手" if is_first else "后手"

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def status_line(self):
        player = self.current_player()
        side = self.side_label(player is self.player1)
        return (f"[{self.GAME_NAME}] 对局 #{self.game_id} | 已下 {len(self.history)} 手 | "
                f"轮到 {player.name}（{side}）")

    def help_text(self):
        return ("命令: undo 撤销上一步 | resign 认输 | save 保存并返回 | tip 提示 | help 帮助 | "
                "走法格式见棋盘说明")

    def tip_text(self):
        return "当前游戏不提供提示。"

    # ------------------------------------------------------------ persistence
    def _log(self, action, details=""):
        now = time.time()
        self.operation_log.append((now, action, details))
        if self.game_id is not None:
            self.db_manager.log_operation(self.game_id, action, details, now)

    def _persist_progress(self):
        if self.game_id is not None:
            self.db_manager.update_progress(self.game_id, len(self.history), " ".join(self.history))
        self.cache.clear()

    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id, start_time, notations):
        """Restore a battle from stored notations without writing to the database."""
        self.game_id = game_id
        self.start_time = start_time
        self.history = []
        self.last_move = None
        for notation in notations:
            info = self._apply_notation(notation)
            self.history.append(notation)
            self.last_move = (notation, info)
        self.cache.clear()

    def suspend(self):
        if self.finished or self.game_id is None:
            return
        self._persist_progress()
        self._log("suspend", f"已下 {len(self.history)} 手")

    def finish(self, winner, victory_result):
        self.finished = True
        self.winner = winner
        self.victory_result = victory_result
        self.cache.clear()
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                " ".join(self.history),
                victory_result,
            )
        winner_name = winner.name if winner is not None else "和棋"
        self._log("finish", f"{victory_result}; winner={winner_name}")

    def forfeit(self):
        if self.finished:
            return
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._log("forfeit", f"{loser.name} 认输")
        self.finish(winner, "forfeit")

    def _commit(self, notation, info):
        self.history.append(notation)
        self.last_move = (notation, info)
        if self.cache.add_move():
            self._persist_progress()
        self._log("move", notation)

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return False, "对局已结束，无法撤销。"
        if not self.history:
            return False, "当前没有可撤销的走法。"
        if self.last_move is None:
            return False, "只能撤销最近一步走法。"
        notation, info = self.last_move
        self._revert_move(info)
        self.history.pop()
        self.last_move = None
        self.cache.remove_move()
        self._persist_progress()
        self._log("undo", notation)
        return True, f"已撤销走法 {notation}。"

    def result_text(self):
        if self.winner is None:
            return f"对局结束：和棋（{self.victory_result}）"
        return f"对局结束：{self.winner.name} 获胜（{self.victory_result}）"

    # ------------------------------------------------------------ input loop
    def run(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_new()
        message = ""
        while not self.finished:
            output_func(self.render())
            output_func(self.status_line())
            if message:
                output_func(message)
                message = ""
            try:
                raw = input_func(f"[{self.current_player().name}] 请输入走法或命令 > ")
            except (EOFError, KeyboardInterrupt):
                output_func("\n检测到中断，对局已自动保存，可稍后通过“继续对局”恢复。")
                self.suspend()
                return "suspended"
            command = (raw or "").strip()
            lowered = command.lower()
            if not command:
                message = "输入为空，请输入走法或命令（输入 help 查看帮助）。"
            elif lowered in ("save", "quit", "exit"):
                self.suspend()
                output_func("对局已保存，返回主菜单。")
                return "suspended"
            elif lowered == "undo":
                _, message = self.undo()
            elif lowered in ("resign", "forfeit"):
                self.forfeit()
            elif lowered in ("help", "?"):
                message = self.help_text()
            elif lowered == "tip":
                message = self.tip_text()
            else:
                _, message = self.try_move(command)
        output_func(self.render())
        output_func(self.result_text())
        return "finished"

    # ------------------------------------------------------------ abstract hooks
    def render(self):
        raise NotImplementedError

    def try_move(self, text):
        raise NotImplementedError

    def _apply_notation(self, notation):
        raise NotImplementedError

    def _revert_move(self, info):
        raise NotImplementedError
