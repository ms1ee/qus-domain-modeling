"""Shared battle flow: lifecycle, move caching, operation logging and command loop."""
import time
from dataclasses import dataclass

CACHE_INTERVAL = 5


@dataclass
class Move:
    move_number: int
    timestamp: float
    notation: str
    is_undone: bool = False


@dataclass
class OperationLog:
    operation_type: str
    timestamp: float
    description: str


class BattleGame:
    """Base class for two-player battles. Subclasses implement the rule engine hooks."""

    GAME_TYPE = ""
    GAME_NAME = ""
    SUPPORTS_UNDO = False

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.operation_logs = []
        self.finished = False
        self.winner = None
        self._can_undo = False

    # ---- derived state -------------------------------------------------
    def active_moves(self):
        return [m for m in self.moves if not m.is_undone]

    def active_notations(self):
        return [m.notation for m in self.active_moves()]

    def current_side(self):
        """0 = player1 (black / red, moves first), 1 = player2."""
        return len(self.active_moves()) % 2

    def player_for_side(self, side):
        return self.player1 if side == 0 else self.player2

    def current_player(self):
        return self.player_for_side(self.current_side())

    def _board_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.board_style

    # ---- hooks for subclasses -------------------------------------------
    def _reset_board(self):
        raise NotImplementedError

    def _place_notation(self, notation):
        raise NotImplementedError

    def _remove_notation(self, notation):
        raise NotImplementedError

    def handle_move_input(self, text):
        raise NotImplementedError

    def prompt(self):
        raise NotImplementedError

    def print_help(self):
        print("H 帮助  U 悔棋  F 认输  Q 暂停并保存")

    # ---- lifecycle -----------------------------------------------------
    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("START", f"开始对局: {self.player1.name} vs {self.player2.name}")
        return self.game_id

    def resume(self, game_id, start_time, notations):
        """Rebuild a saved battle from its cached move sequence."""
        self.game_id = game_id
        self.start_time = start_time
        self.finished = False
        self._reset_board()
        for notation in notations:
            if not self._place_notation(notation):
                raise ValueError(f"非法走法记录: {notation}")
            self.moves.append(Move(len(self.moves) + 1, time.time(), notation))
        self._can_undo = False
        self.db_manager.mark_ongoing(game_id)
        self._log("RESUME", f"从缓存恢复对局，已有 {len(notations)} 步")

    def _log(self, operation_type, description):
        entry = OperationLog(operation_type, time.time(), description)
        self.operation_logs.append(entry)
        if self.game_id is not None:
            self.db_manager.add_operation_log(
                self.game_id, operation_type, description, int(entry.timestamp)
            )

    def _sync_cache(self, force=False):
        if self.game_id is None:
            return
        notations = self.active_notations()
        if force or len(notations) % CACHE_INTERVAL == 0:
            self.db_manager.update_progress(self.game_id, len(notations), " ".join(notations))

    def _record_move(self, notation):
        number = len(self.active_moves()) + 1
        self.moves.append(Move(number, time.time(), notation))
        self._can_undo = True
        self._sync_cache()

    def _after_move(self):
        self._sync_cache()

    def _finish(self, winner_side, reason):
        if self.finished:
            return
        self.finished = True
        self.end_time = int(time.time())
        self.winner = None if winner_side is None else self.player_for_side(winner_side)
        notations = self.active_notations()
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db_manager.finish_game(
                self.game_id, winner_id, self.end_time, len(notations), " ".join(notations)
            )
        self._log("FINISH", reason)
        print(f"\n对局结束：{reason}")

    def suspend(self):
        """Save progress and mark the battle unfinished so it can be continued later."""
        if self.game_id is None or self.finished:
            return
        notations = self.active_notations()
        self.db_manager.suspend_game(self.game_id, len(notations), " ".join(notations))
        self._log("SUSPEND", "对局暂停并保存进度")

    # ---- player commands -----------------------------------------------
    def undo(self):
        if not self.SUPPORTS_UNDO:
            print("该棋种不支持悔棋。")
            return
        if self.finished:
            return
        active = self.active_moves()
        if not active:
            print("当前没有可以悔的棋。")
            return
        if not self._can_undo:
            print("只能悔最后一步棋。")
            return
        last = active[-1]
        last.is_undone = True
        self._remove_notation(last.notation)
        self._can_undo = False
        self._log("UNDO", f"悔棋: {last.notation}")
        self._sync_cache(force=True)
        print("已悔棋。")

    def forfeit(self):
        if self.finished:
            return
        side = self.current_side()
        loser = self.player_for_side(side)
        winner = self.player_for_side(1 - side)
        self._log("FORFEIT", f"{loser.name} 认输")
        self._finish(1 - side, f"{loser.name} 认输，{winner.name} 获胜")

    def handle_command(self, text):
        cmd = text.strip().upper()
        if cmd == "U":
            self.undo()
        elif cmd == "F":
            self.forfeit()
        elif cmd == "H":
            self.print_help()
        else:
            self.handle_move_input(text.strip())

    def show_board(self):
        print()
        print(f"{self.GAME_NAME}  {self.player1.name}(先手) vs {self.player2.name}")
        print(self.board.render(self._board_style()))
        notations = self.active_notations()
        last = notations[-1] if notations else "无"
        print(f"手数: {len(notations)}  最近一步: {last}")

    def run(self):
        """Interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        print(f"\n{self.GAME_NAME}对局进行中。")
        try:
            while not self.finished:
                self.show_board()
                try:
                    text = input(self.prompt()).strip()
                except EOFError:
                    text = "Q"
                if not text:
                    continue
                if text.upper() in ("Q", "QUIT"):
                    self.suspend()
                    print("对局已暂停，可在主菜单选择『继续对局』恢复。")
                    return "suspended"
                self.handle_command(text)
        except KeyboardInterrupt:
            self.suspend()
            print("\n对局已中断并保存进度。")
            return "suspended"
        return "finished"
