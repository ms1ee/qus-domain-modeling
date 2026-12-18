"""Shared battle logic: move recording, cache flushing, undo, forfeit and the input loop."""
import json
import time

STYLE_SPACING = {"compact": 1, "standard": 2, "expanded": 3}
EXIT_COMMANDS = ("exit", "menu", "back", "返回", "退出")
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    FLUSH_INTERVAL = 5
    SUPPORTS_UNDO = False

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.started = False
        self.finished = False
        self.winner = None
        self.moves = []
        self.pending = []
        self.last_flushed = 0
        self.output = print

    # ---- helpers ----
    def _say(self, text=""):
        self.output(text)

    def _spacing(self):
        style = "standard"
        if self.config is not None:
            style = self.config.get_display_style()
        return STYLE_SPACING.get(style, 2)

    def current_player(self):
        return self.player1 if len(self.moves) % 2 == 0 else self.player2

    def opponent_of(self, player):
        if str(player.player_id) == str(self.player1.player_id):
            return self.player2
        return self.player1

    def _log(self, operation, description):
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation, time.time(), description)

    def _record_move(self, coordinate, player, timestamp=None, persist=True, **extra):
        mv = {
            "seq": len(self.moves) + 1,
            "player_id": str(player.player_id),
            "coordinate": coordinate,
            "timestamp": float(timestamp) if timestamp is not None else time.time(),
        }
        mv.update(extra)
        self.moves.append(mv)
        if persist and self.game_id is not None:
            self.pending.append(mv)
            if len(self.pending) >= self.FLUSH_INTERVAL:
                self.flush()
        return mv

    def flush(self):
        """Write cached moves to the database (periodic cache flush / exit safety)."""
        if self.game_id is None or not self.pending:
            return
        records = [(m["seq"], m["player_id"], m["coordinate"], m["timestamp"]) for m in self.pending]
        self.db.append_moves(self.game_id, records, len(self.moves))
        self.last_flushed = self.pending[-1]["seq"]
        self.db.save_cache(self.game_id, self.FLUSH_INTERVAL, self.last_flushed,
                           json.dumps([r[2] for r in records], ensure_ascii=False))
        self.pending = []

    def start_new(self):
        if self.started:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self.started = True
        self._log("start", f"{self.GAME_NAME}对局开始: {self.player1.name} vs {self.player2.name}")

    def resume(self, game_id):
        """Restore an unfinished battle from the database by replaying its moves."""
        rec = self.db.get_game(game_id)
        if rec is None:
            raise ValueError("对局不存在")
        self.game_id = game_id
        self.start_time = rec["start_time"]
        self.started = True
        self.moves = []
        self.pending = []
        for row in self.db.get_moves(game_id):
            self._replay_move(row["coordinate"], str(row["player_id"]), row["timestamp"])
        self.last_flushed = len(self.moves)
        self._log("resume", "从数据库恢复对局")

    def undo_last(self):
        if not self.moves:
            return False
        mv = self.moves.pop()
        if self.pending and self.pending[-1] is mv:
            self.pending.pop()
        elif self.game_id is not None:
            self.db.delete_move(self.game_id, mv["seq"], len(self.moves))
        self._revert_move(mv)
        self._log("undo", f"撤销第{mv['seq']}步 {mv['coordinate']}")
        return True

    def _conclude(self, winner, reason):
        if self.finished:
            return
        self.winner = winner
        self.finished = True
        if self.game_id is not None:
            self.flush()
            winner_id = winner.player_id if winner is not None else None
            sequence = ",".join(m["coordinate"] for m in self.moves)
            self.db.finish_game(self.game_id, winner_id, time.time(), len(self.moves), sequence)
            self._log("finish", reason)
        self._say(f"对局结束: {reason}")

    def forfeit(self):
        loser = self.current_player()
        winner = self.opponent_of(loser)
        self._conclude(winner, f"{loser.name} 认输，{winner.name} 获胜")

    def suspend(self):
        if self.game_id is not None and not self.finished:
            self.flush()
            self._log("suspend", "对局暂停，进度已保存")

    def render(self):
        for line in self.render_lines():
            self._say(line)

    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.output = output_func
        if not self.started:
            self.start_new()
        while not self.finished:
            self.render()
            self._say(f"当前轮到: {self.current_player().name}")
            try:
                text = input_func("请输入指令> ")
            except (EOFError, KeyboardInterrupt):
                self.suspend()
                return "suspended"
            text = (text or "").strip()
            if not text:
                continue
            low = text.lower()
            if low in EXIT_COMMANDS:
                self.suspend()
                return "suspended"
            if low in UNDO_COMMANDS:
                if not self.SUPPORTS_UNDO:
                    self._say("本游戏不支持悔棋")
                elif self.undo_last():
                    self._say("已撤销上一步")
                else:
                    self._say("没有可撤销的棋步")
                continue
            if low in FORFEIT_COMMANDS:
                self.forfeit()
                continue
            self.handle_input(text)
        self.render()
        return "finished"

    # ---- subclass hooks ----
    def render_lines(self):
        raise NotImplementedError

    def handle_input(self, text):
        raise NotImplementedError

    def _replay_move(self, coordinate, player_id, timestamp):
        raise NotImplementedError

    def _revert_move(self, mv):
        pass
