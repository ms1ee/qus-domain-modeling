"""Shared battle flow used by Gomoku and Chinese Chess."""

import time

CACHE_INTERVAL = 5

COMMON_HELP = (
    "指令说明：直接输入走法坐标；u=悔棋(仅可悔最近一步)；f=认输；"
    "tip=局面提示(残局阶段)；s=暂存并返回主菜单；h=帮助"
)


class BaseBattle:
    """Generic two-player battle: turn handling, caching, logging, persistence."""

    GAME_TYPE = ""
    GAME_NAME = ""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = (player1, player2)
        self.db = db_manager
        self.config = config_manager
        self.current_index = 0
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.result = None
        self.winner_index = None
        self.cache_flush_count = 0
        self.operation_log = []
        self._undo_available = False

    # ----- hooks implemented by subclasses ------------------------------
    def parse_move(self, text):
        raise NotImplementedError

    def parse_error_message(self):
        return "走法格式错误。"

    def is_valid_move(self, move, side):
        raise NotImplementedError

    def apply_move(self, move, side):
        """Apply move on board; returns an undo token."""
        raise NotImplementedError

    def undo_move_on_board(self, move, side, token):
        raise NotImplementedError

    def format_move(self, move):
        raise NotImplementedError

    def check_victory(self, move, side):
        return False

    def check_warnings(self, move, side):
        return []

    def has_legal_move(self, side):
        return True

    def is_board_full(self):
        return False

    def side_name(self, index):
        raise NotImplementedError

    def render_board(self):
        raise NotImplementedError

    def get_tip(self):
        return "该游戏暂不提供提示功能。"

    # ----- common helpers ----------------------------------------------
    def _display_style(self):
        if self.config is None:
            return "standard"
        return self.config.get_display_style()

    def current_player(self):
        return self.players[self.current_index]

    def status_line(self):
        player = self.current_player()
        return (f"当前行棋：{player.name}（{self.side_name(self.current_index)}）"
                f" | 已走 {len(self.moves)} 步")

    def _log(self, operation, details):
        now = time.time()
        self.operation_log.append((now, operation, details))
        if self.game_id is not None:
            self.db.log_operation(self.game_id, operation, details, now)

    def _make_record(self, move, side, coordinate, timestamp, token):
        return {
            "move_number": len(self.moves) + 1,
            "player_index": side,
            "player_id": self.players[side].player_id,
            "coordinate": coordinate,
            "timestamp": timestamp,
            "move": move,
            "token": token,
        }

    def _cache_rows(self):
        return [
            (m["move_number"], m["player_id"], m["coordinate"], m["timestamp"])
            for m in self.moves
        ]

    # ----- lifecycle ---------------------------------------------------
    def start_new(self):
        self.start_time = time.time()
        self.game_id = self.db.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.db.set_unfinished_battle(self.game_id)
        self._log("start", f"{self.player1.name} vs {self.player2.name}")

    def load_record(self, battle, move_rows):
        """Restore an unfinished battle from DB rows (recovery from cache)."""
        self.game_id = battle["battle_id"]
        self.start_time = battle["start_time"]
        self.moves = []
        self.current_index = 0
        self.finished = False
        for row in move_rows:
            move = self.parse_move(row["coordinate"])
            if move is None:
                raise ValueError(f"无法解析缓存走法：{row['coordinate']}")
            side = self.current_index
            token = self.apply_move(move, side)
            self.moves.append(
                self._make_record(move, side, row["coordinate"], row["timestamp"], token)
            )
            self.current_index = 1 - side
        self._undo_available = False
        self.db.set_unfinished_battle(self.game_id)
        self._log("resume", f"已从缓存恢复 {len(self.moves)} 步")

    def flush_cache(self):
        if self.game_id is None:
            return
        self.db.replace_moves(self.game_id, self._cache_rows())
        self.db.update_progress(self.game_id, len(self.moves))
        self.cache_flush_count += 1

    def suspend(self):
        if self.finished or self.game_id is None:
            return
        self.flush_cache()
        self.db.set_unfinished_battle(self.game_id)
        self.db.record_exit(time.time())
        self._log("suspend", "对局暂存退出")

    def _finish(self, winner_index, result):
        self.finished = True
        self.winner_index = winner_index
        self.result = result
        end_time = time.time()
        winner_id = self.players[winner_index].player_id if winner_index is not None else None
        sequence = " ".join(m["coordinate"] for m in self.moves)
        self.db.replace_moves(self.game_id, self._cache_rows())
        self.db.finish_game(self.game_id, winner_id, end_time, len(self.moves),
                            sequence, result=result)
        self.db.set_unfinished_battle(None)
        self._log("finish", f"result={result} winner={winner_id}")

    def forfeit(self):
        if self.finished:
            return
        side = self.current_index
        self._log("forfeit", f"{self.side_name(side)}认输")
        self._finish(1 - side, "forfeit")

    def result_message(self):
        if self.result == "draw":
            return "对局和棋。"
        winner = self.players[self.winner_index]
        suffix = "（对方认输）" if self.result == "forfeit" else ""
        return f"对局结束，{winner.name}（{self.side_name(self.winner_index)}）获胜{suffix}！"

    # ----- moves -------------------------------------------------------
    def make_move(self, text):
        if self.finished:
            return False, "对局已结束。"
        if self.game_id is None:
            self.start_new()
        move = self.parse_move(text)
        if move is None:
            return False, self.parse_error_message()
        side = self.current_index
        if not self.is_valid_move(move, side):
            return False, "非法走法：位置不可用，或违反该棋子走法规则/会导致己方被将军。"
        token = self.apply_move(move, side)
        coordinate = self.format_move(move)
        self.moves.append(self._make_record(move, side, coordinate, time.time(), token))
        self._undo_available = True
        self._log("move", f"{self.side_name(side)} {coordinate}")

        if self.check_victory(move, side):
            self._finish(side, "win")
            return True, f"落子 {coordinate}。{self.result_message()}"

        warnings = self.check_warnings(move, side)
        self.current_index = 1 - side
        if len(self.moves) % CACHE_INTERVAL == 0:
            self.flush_cache()
        if self.is_board_full():
            self._finish(None, "draw")
            return True, f"落子 {coordinate}。{self.result_message()}"
        if not self.has_legal_move(self.current_index):
            self._finish(side, "win")
            return True, f"落子 {coordinate}。对方无合法走法。{self.result_message()}"

        message = f"{self.side_name(side)}落子 {coordinate}"
        if warnings:
            message += "  " + " ".join(warnings)
        return True, message

    def undo_last_move(self):
        if self.finished:
            return False, "对局已结束，无法悔棋。"
        if not self.moves:
            return False, "当前没有可以悔的棋。"
        if not self._undo_available:
            return False, "只能悔棋最近的一步，且每步只能悔一次。"
        record = self.moves.pop()
        self.undo_move_on_board(record["move"], record["player_index"], record["token"])
        self.current_index = record["player_index"]
        self._undo_available = False
        if self.game_id is not None:
            self.db.delete_moves_from(self.game_id, record["move_number"])
        self._log("undo", f"撤销 {record['coordinate']}")
        return True, f"已悔棋，撤销 {record['coordinate']}，轮到 {self.current_player().name}。"

    # ----- interactive loop --------------------------------------------
    def run(self, input_func=input, output_func=print):
        """Interactive console loop. Returns 'finished' or 'suspended'."""
        out = output_func
        if self.game_id is None:
            self.start_new()
        out(f"===== {self.GAME_NAME} 对局 #{self.game_id}："
            f"{self.player1.name}（先手）vs {self.player2.name} =====")
        out(COMMON_HELP)
        while not self.finished:
            out(self.render_board())
            out(self.status_line())
            try:
                raw = input_func("请输入走法或指令> ")
            except (EOFError, KeyboardInterrupt):
                out("\n检测到输入中断，对局已暂存。")
                self.suspend()
                return "suspended"
            command = raw.strip().lower()
            if not command:
                continue
            if command in ("s", "save", "q", "quit"):
                self.suspend()
                out("对局已暂存并返回主菜单。")
                return "suspended"
            if command in ("u", "undo"):
                _, msg = self.undo_last_move()
            elif command in ("f", "forfeit"):
                answer = input_func("确认认输？(y/n)> ").strip().lower()
                if answer in ("y", "yes", "是"):
                    self.forfeit()
                    msg = self.result_message()
                else:
                    msg = "已取消认输。"
            elif command in ("h", "help", "?"):
                msg = COMMON_HELP
            elif command == "tip":
                msg = self.get_tip()
            else:
                _, msg = self.make_move(raw)
            out(msg)
        out(self.render_board())
        out(self.result_message())
        return "finished"
