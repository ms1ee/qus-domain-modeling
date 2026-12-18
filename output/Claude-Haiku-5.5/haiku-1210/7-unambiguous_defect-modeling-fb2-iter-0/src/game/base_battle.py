"""Shared battle flow: move history, undo, forfeit, log caching and persistence."""

import time

CACHE_FLUSH_INTERVAL = 5
QUIT_COMMANDS = ("save", "quit", "exit", "退出", "保存")
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "认输")
HELP_COMMANDS = ("help", "帮助", "?")
HELP_TEXT = (
    "可用指令：\n"
    "  落子: 直接输入坐标（五子棋如 A10；象棋如 b7b0）\n"
    "  undo / 悔棋   : 撤销上一步（仅限最后一步）\n"
    "  forfeit / 认输 : 当前行动方认输\n"
    "  save / 退出   : 保存并返回主菜单（对局保持未完成状态）\n"
    "  help / 帮助   : 显示本帮助"
)


class BattleLogCache:
    """Caches move records and flushes them to the DataStore every CACHE_FLUSH_INTERVAL moves."""

    def __init__(self, db_manager, game_id, cache_size=CACHE_FLUSH_INTERVAL):
        self.db_manager = db_manager
        self.game_id = game_id
        self.cache_size = cache_size
        self._pending = []
        self.last_flush_time = None

    @property
    def pending_move_count(self):
        return len(self._pending)

    def add(self, move_index, player_id, coordinate):
        self._pending.append((move_index, player_id, coordinate))
        if len(self._pending) >= self.cache_size:
            self.flush()

    def flush(self):
        if self._pending:
            self.db_manager.save_moves(self.game_id, list(self._pending))
            self._pending = []
        self.last_flush_time = time.time()

    def remove_move(self, move_index):
        self._pending = [m for m in self._pending if m[0] != move_index]
        self.db_manager.delete_move(self.game_id, move_index)


class BaseBattle:
    """Common battle logic. Subclasses implement the rule engine hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.cache = None
        self.start_time = None
        self.history = []
        self.current_index = 0
        self.last_record = None
        self.finished = False
        self.winner_index = None
        self.notice = ""

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def players(self):
        return (self.player1, self.player2)

    def current_player(self):
        return self.players[self.current_index]

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _log(self, operation_type, detail=""):
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, detail, time.time())

    def move_sequence(self):
        return " ".join(record["coordinate"] for record in self.history)

    def result_text(self):
        if not self.finished:
            return "对局未结束"
        if self.winner_index is None:
            return "本局和棋"
        return f"胜者: {self.players[self.winner_index].name}"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start_new(self):
        if self.game_id is not None:
            raise RuntimeError("battle already started")
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = BattleLogCache(self.db_manager, self.game_id)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")
        return self.game_id

    def restore(self, game_id, start_time, moves):
        """Rebuild an unfinished battle by replaying the persisted moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.cache = BattleLogCache(self.db_manager, game_id)
        for move in moves:
            ok, message = self.submit_move(move["coordinate"], record_it=False)
            if not ok:
                raise ValueError(f"第 {move['move_index']} 步 {move['coordinate']} 无法恢复: {message}")
        self._log("resume", f"restored {len(moves)} moves")

    def suspend(self):
        if self.cache is not None and not self.finished:
            self.cache.flush()
            self._log("suspend", f"saved {len(self.history)} moves")

    def _finish(self, winner_index):
        if self.finished:
            return
        self.finished = True
        self.winner_index = winner_index
        self.cache.flush()
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        self.db_manager.finish_game(self.game_id, winner_id, time.time(), len(self.history),
                                    self.move_sequence())
        self._log("finish", self.result_text())

    # ------------------------------------------------------------------
    # Moves
    # ------------------------------------------------------------------
    def submit_move(self, text, record_it=True):
        """Validate and apply a move. Returns (success, message)."""
        if self.finished:
            return False, "对局已经结束"
        self.notice = ""
        mover = self.current_index
        try:
            coordinate, undo = self._try_move(text)
        except ValueError as exc:
            return False, str(exc)

        record = {
            "index": len(self.history) + 1,
            "player_index": mover,
            "coordinate": coordinate,
            "undo": undo,
        }
        self.history.append(record)
        self.last_record = record
        if record_it and self.cache is not None:
            self.cache.add(record["index"], self.players[mover].player_id, coordinate)

        over, winner = self._outcome(record)
        if over:
            self._finish(winner)
        else:
            self.current_index = 1 - mover
        message = self.notice or f"第 {record['index']} 步 {coordinate} 落子成功"
        return True, message

    def undo_last_move(self):
        if self.finished:
            return False, "对局已结束，无法悔棋"
        record = self.last_record
        if record is None:
            return False, "没有可以撤销的落子（只能撤销最后一步）"
        self._revert(record["undo"])
        self.history.pop()
        self.cache.remove_move(record["index"])
        self.current_index = record["player_index"]
        self.last_record = None
        self._log("undo", f"undo move {record['index']} {record['coordinate']}")
        return True, f"已撤销第 {record['index']} 步 {record['coordinate']}"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束"
        loser = self.current_index
        winner = 1 - loser
        self._log("forfeit", f"{self.players[loser].name} forfeited")
        self._finish(winner)
        return True, f"{self.players[loser].name} 认输，{self.players[winner].name} 获胜"

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            raise RuntimeError("battle has not been started")
        message = "输入 help 查看指令"
        while not self.finished:
            print()
            print(self.render())
            print(message)
            try:
                raw = input(f"[{self.current_player().name}] 请落子或输入指令> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            if not raw:
                message = "输入不能为空"
                continue
            cmd = raw.lower()
            if cmd in QUIT_COMMANDS:
                self.suspend()
                return "suspended"
            if cmd in UNDO_COMMANDS:
                _, message = self.undo_last_move()
                continue
            if cmd in FORFEIT_COMMANDS:
                _, message = self.forfeit()
                continue
            if cmd in HELP_COMMANDS:
                message = HELP_TEXT
                continue
            extra = self.handle_extra_command(raw)
            if extra is not None:
                message = extra
                continue
            _, message = self.submit_move(raw)

        print()
        print(self.render())
        print(self.result_text())
        return "finished"

    # ------------------------------------------------------------------
    # Hooks for subclasses
    # ------------------------------------------------------------------
    def render(self):
        raise NotImplementedError

    def _try_move(self, text):
        """Return (canonical_coordinate, undo_data); raise ValueError when invalid."""
        raise NotImplementedError

    def _revert(self, undo):
        raise NotImplementedError

    def _outcome(self, record):
        """Return (game_over, winner_index_or_None)."""
        raise NotImplementedError

    def handle_extra_command(self, text):
        return None
