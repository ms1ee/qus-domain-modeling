"""Shared battle flow: turn loop, undo, forfeit, real-time move caching and recovery."""
import time

CACHE_SIZE = 5
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    TURN_LABEL = "走法"
    CACHE_SIZE = CACHE_SIZE
    SUPPORTS_TIP = False

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.current = 1
        self.game_id = None
        self.start_time = None
        self.move_count = 0
        self.move_coords = []
        self.last_move = None
        self.cache = []
        self.finished = False
        self.winner = None
        self.result_text = ""
        self.operation_log = []

    # ----- players and separators -----
    def player_of(self, index):
        return self.player1 if index == 1 else self.player2

    @property
    def current_player(self):
        return self.player_of(self.current)

    def _separator(self):
        return SEPARATORS.get(getattr(self.config, "display_style", "standard"), " ")

    # ----- persistence -----
    def _log_operation(self, op_type, detail):
        timestamp = int(time.time())
        self.operation_log.append((op_type, detail, timestamp))
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, op_type, detail, timestamp)

    def _ensure_record(self):
        if self.game_id is not None:
            return
        self.start_time = int(time.time())
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time)
        self._log_operation("start", f"{self.player1.name} vs {self.player2.name}")

    def _record_move(self, entry):
        self.cache.append(entry)
        if len(self.cache) >= self.CACHE_SIZE:
            self.flush_cache()

    def flush_cache(self):
        """Write cached moves to the database in one transaction."""
        if self.game_id is None or not self.cache:
            self.cache = []
            return 0
        rows = [{
            "seq_no": e["seq_no"],
            "player_id": e["player_id"],
            "coordinate": e["coordinate"],
            "notation": e["notation"],
            "timestamp": e["timestamp"],
        } for e in self.cache]
        self.db.save_moves(self.game_id, rows)
        self.cache = []
        return len(rows)

    def _finish(self, winner_index, reason):
        self.flush_cache()
        self.finished = True
        self.winner = self.player_of(winner_index) if winner_index else None
        self.result_text = reason
        winner_id = self.winner.player_id if self.winner else None
        self.db.finish_game(self.game_id, winner_id, int(time.time()),
                            self.move_count, " ".join(self.move_coords))
        self._log_operation("finish", reason)

    # ----- recovery -----
    def resume(self, game_id, moves):
        """Rebuild the in-memory board from persisted moves (used by 'Continue Battle')."""
        self.game_id = game_id
        for number, row in enumerate(moves, start=1):
            index = 1 if number % 2 == 1 else 2
            self.current = index
            ok, message, entry = self._try_move(row["coordinate"], index)
            if not ok:
                raise ValueError(f"无法恢复第{number}步: {message}")
            entry.update(seq_no=number, player_index=index,
                         player_id=self.player_of(index).player_id,
                         timestamp=row["timestamp"])
            self.move_count = number
            self.move_coords.append(entry["coordinate"])
            self.last_move = entry
            if entry.get("win"):
                self.finished = True
                self.winner = self.player_of(index)
                self.result_text = f"{self.winner.name} 获胜"
                return
            if entry.get("draw"):
                self.finished = True
                self.result_text = "平局"
                return
            self.current = 3 - index
        self.current = 1 if self.move_count % 2 == 0 else 2
        self.current = 3 - (1 if self.move_count % 2 == 0 else 2) if self.move_count else 1

    # ----- user actions -----
    def undo(self):
        if self.finished:
            return False, "对局已结束，无法悔棋"
        if self.last_move is None:
            return False, "没有可以悔的棋"
        entry = self.last_move
        self._revert(entry)
        if self.cache and self.cache[-1]["seq_no"] == entry["seq_no"]:
            self.cache.pop()
        elif self.game_id is not None:
            self.db.delete_move(self.game_id, entry["seq_no"])
        self.move_count -= 1
        self.move_coords.pop()
        self.last_move = None
        self.current = entry["player_index"]
        self._log_operation("undo", f"撤销第{entry['seq_no']}步 {entry['coordinate']}")
        return True, "已悔棋（仅可撤销上一步）"

    def forfeit(self):
        loser = self.current
        winner = 3 - loser
        self._log_operation("forfeit", f"{self.player_of(loser).name} 认输")
        self._finish(winner, f"{self.player_of(loser).name} 认输，{self.player_of(winner).name} 获胜")

    def _handle_move(self, raw):
        ok, message, entry = self._try_move(raw, self.current)
        if not ok:
            print(f"错误: {message}")
            return
        index = self.current
        entry.update(seq_no=self.move_count + 1, player_index=index,
                     player_id=self.player_of(index).player_id,
                     timestamp=int(time.time()))
        self.move_count += 1
        self.move_coords.append(entry["coordinate"])
        self.last_move = entry
        self._record_move(entry)
        print(f"{self.player_of(index).name} 走子: {entry['notation']}")
        if entry.get("warning"):
            print(entry["warning"])
        if entry.get("win"):
            self._finish(index, f"{self.player_of(index).name} 获胜！")
            return
        if entry.get("draw"):
            self._finish(None, "平局")
            return
        self.current = 3 - index

    def _show_tip(self):
        print("本游戏不提供提示功能")

    def help_text(self):
        extra = " | tip 提示" if self.SUPPORTS_TIP else ""
        return ("命令说明: 输入走法落子 | undo 悔棋(仅上一步) | forfeit 认输 | "
                "quit 暂存退出(稍后可继续)" + extra)

    def play(self):
        """Run the interactive turn loop. Returns 'finished' or 'suspended'."""
        if self.finished:
            return "finished"
        self._ensure_record()
        print(f"\n===== {self.GAME_NAME} 对局 #{self.game_id} =====")
        print(f"玩家1: {self.player1.name}    玩家2: {self.player2.name}")
        print(self.help_text())
        try:
            while not self.finished:
                self.render()
                raw = input(f"[{self.current_player.name}] 请输入{self.TURN_LABEL}: ").strip()
                command = raw.lower()
                if command in ("quit", "exit", "save", "q"):
                    self.flush_cache()
                    self._log_operation("suspend", "暂存退出")
                    return "suspended"
                if command == "undo":
                    _, message = self.undo()
                    print(message)
                elif command in ("forfeit", "resign"):
                    self.forfeit()
                elif command in ("help", "?"):
                    print(self.help_text())
                elif command == "tip":
                    self._show_tip()
                elif command == "":
                    continue
                else:
                    self._handle_move(raw)
        except EOFError:
            self.flush_cache()
            return "suspended"
        self.render()
        print(self.result_text)
        return "finished"

    # ----- to be implemented by subclasses -----
    def render(self):
        raise NotImplementedError

    def _try_move(self, text, index):
        raise NotImplementedError

    def _revert(self, entry):
        raise NotImplementedError
