"""Shared battle lifecycle: move caching, undo, forfeit, persistence and the
interactive command loop used by every board game."""
import time

EXIT_COMMANDS = ("save", "exit", "quit", "退出", "保存")
UNDO_COMMANDS = ("undo", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
TIP_COMMANDS = ("tip", "提示")
HELP_COMMANDS = ("help", "帮助", "?")

HELP_TEXT = (
    "可用命令：\n"
    "  <走法>         落子（五子棋如 A10；象棋如 b2b4 或 b2 b4）\n"
    "  undo / 悔棋    悔棋（只能撤销上一步，每步仅一次）\n"
    "  forfeit / 认输 当前回合方认输\n"
    "  tip / 提示     残局提示（极小极大搜索，仅残局阶段）\n"
    "  save / 退出    保存对局并返回主菜单\n"
    "  help / 帮助    显示本帮助"
)


class BaseGame:
    GAME_TYPE = ""
    CACHE_SIZE = 5

    def __init__(self, player1, player2, db_manager, config_manager):
        self.players = [player1, player2]
        self.db = db_manager
        self.config = config_manager
        self.game_id = None
        self.start_time = None
        self.current = 0
        self.symbols = ("X", "O")
        self.history = []          # active moves, each entry is a dict
        self.cache = []            # moves not yet written to the database
        self.operation_log = []
        self.finished = False
        self.winner_side = None
        self.result = None
        self._sequence = 0
        self._undo_available = False

    # ------------------------------------------------------ subclass hooks
    def _parse_input(self, text):
        raise NotImplementedError

    def _apply(self, data):
        raise NotImplementedError

    def _revert(self, undo_info):
        raise NotImplementedError

    def _outcome(self, data):
        """Return None (continue), 'win' (side that just moved wins) or 'draw'."""
        raise NotImplementedError

    def _warnings(self, data):
        return []

    def _render_board(self):
        raise NotImplementedError

    def _tip(self):
        return "该棋种暂不提供提示功能。"

    # ------------------------------------------------------ helpers
    def player_name(self, side):
        return self.players[side].name

    def current_label(self):
        return f"{self.player_name(self.current)}（{self.symbols[self.current]}）"

    def move_sequence(self):
        return ";".join(entry["token"] for entry in self.history)

    def log(self, operation_type, details):
        timestamp = time.time()
        self.operation_log.append((operation_type, timestamp, details))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, operation_type, timestamp, details)

    def show(self):
        print(self._render_board())
        if not self.finished:
            print(f"当前回合: {self.current_label()}  已走步数: {len(self.history)}")

    # ------------------------------------------------------ lifecycle
    def start(self):
        if self.game_id is not None:
            return
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE,
            self.players[0].player_id,
            self.players[1].player_id,
            self.start_time,
        )
        self.config.set_unfinished_battle(self.game_id)
        self.log("start", f"{self.players[0].name} vs {self.players[1].name}")

    def resume(self, game_id):
        """Rebuild the in-memory state of an unfinished battle from the database."""
        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError("未找到对应的对局记录。")
        self.game_id = game_id
        self.start_time = record["start_time"]
        self.current = 0
        self.history = []
        for row in self.db.get_moves(game_id):
            data = self._parse_input(row["coordinate"])
            undo_info = self._apply(data)
            self._sequence = max(self._sequence, int(row["move_number"]))
            self.history.append({
                "token": data["token"],
                "side": self.current,
                "undo": undo_info,
                "move_number": int(row["move_number"]),
                "timestamp": float(row["timestamp"]),
                "saved": True,
            })
            self.current = 1 - self.current
        self._undo_available = False
        self.config.set_unfinished_battle(game_id)
        self.log("resume", f"恢复对局，已恢复 {len(self.history)} 步")

    def flush(self):
        """Write cached moves to the database (called every CACHE_SIZE moves)."""
        if self.game_id is None or not self.cache:
            return
        records = [(e["move_number"], e["token"], e["timestamp"]) for e in self.cache]
        self.db.save_moves(self.game_id, records)
        for entry in self.cache:
            entry["saved"] = True
        self.cache = []
        if not self.finished:
            self.db.update_current_turn(self.game_id, self.players[self.current].player_id)

    def suspend(self):
        if self.game_id is None or self.finished:
            return
        self.flush()
        self.log("suspend", "保存并退出")
        self.config.set_unfinished_battle(self.game_id)
        self.config.record_exit()

    def finish(self, winner_side, result):
        if self.finished or self.game_id is None:
            return
        self.flush()
        winner_id = self.players[winner_side].player_id if winner_side is not None else None
        self.db.finish_game(
            self.game_id,
            winner_id,
            time.time(),
            len(self.history),
            self.move_sequence(),
            result=result,
        )
        self.finished = True
        self.winner_side = winner_side
        self.result = result
        self.log("finish", f"result={result} winner={winner_id}")
        self.config.clear_unfinished_battle()

    # ------------------------------------------------------ actions
    def try_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        self.start()
        try:
            data = self._parse_input(text)
        except ValueError as exc:
            return False, str(exc)

        mover = self.current
        undo_info = self._apply(data)
        self._sequence += 1
        entry = {
            "token": data["token"],
            "side": mover,
            "undo": undo_info,
            "move_number": self._sequence,
            "timestamp": time.time(),
            "saved": False,
        }
        self.history.append(entry)
        self.cache.append(entry)
        self.current = 1 - self.current
        self._undo_available = True
        self.log("move", f"{self.player_name(mover)} {entry['token']}")
        if len(self.cache) >= self.CACHE_SIZE:
            self.flush()

        notes = [f"{self.player_name(mover)} 走子：{entry['token']}"]
        outcome = self._outcome(data)
        if outcome == "win":
            self.finish(mover, "win")
            notes.append(f"对局结束，{self.player_name(mover)} 获胜！")
        elif outcome == "draw":
            self.finish(None, "draw")
            notes.append("对局结束，平局。")
        else:
            notes.extend(self._warnings(data))
        return True, "\n".join(notes)

    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.history:
            return False, "当前没有可悔的棋。"
        if not self._undo_available:
            return False, "只能撤销上一步，且每步只能悔棋一次。"
        entry = self.history.pop()
        self._revert(entry["undo"])
        self.current = entry["side"]
        if entry["saved"]:
            self.db.mark_move_undone(self.game_id, entry["move_number"])
        else:
            self.cache = [item for item in self.cache if item is not entry]
        self._undo_available = False
        self.log("undo", f"撤销 {entry['token']}")
        return True, f"已悔棋：撤销 {entry['token']}，轮到 {self.current_label()}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        self.start()
        loser = self.current
        winner = 1 - loser
        self.log("forfeit", f"{self.player_name(loser)} 认输")
        self.finish(winner, "forfeit")
        return True, f"{self.player_name(loser)} 认输，{self.player_name(winner)} 获胜！"

    # ------------------------------------------------------ loop
    def run(self):
        self.start()
        self.show()
        try:
            while not self.finished:
                try:
                    text = input(f"\n轮到 {self.current_label()} 行动，请输入: ").strip()
                except EOFError:
                    print()
                    self.suspend()
                    print("对局已保存。")
                    return
                if not text:
                    continue
                command = text.lower()
                if command in EXIT_COMMANDS:
                    self.suspend()
                    print("对局已保存，返回主菜单。")
                    return
                if command in HELP_COMMANDS:
                    print(HELP_TEXT)
                    continue
                if command in TIP_COMMANDS:
                    print(self._tip())
                    continue
                if command in UNDO_COMMANDS:
                    ok, message = self.undo()
                elif command in FORFEIT_COMMANDS:
                    ok, message = self.forfeit()
                else:
                    ok, message = self.try_move(text)
                print(message)
                if ok:
                    self.show()
        except KeyboardInterrupt:
            print()
            self.suspend()
            print("检测到中断，对局已保存。")
        finally:
            self.flush()
