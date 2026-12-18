"""Shared game flow: turn handling, undo, forfeit, saving and recovery."""

import time

from game.move_cache import MoveCache

COMMAND_UNDO = ("undo", "悔棋")
COMMAND_FORFEIT = ("forfeit", "认输")
COMMAND_SAVE = ("save", "exit", "保存退出", "退出")
COMMAND_TIP = ("tip", "提示")
COMMAND_HELP = ("help", "帮助")

COMMON_HELP = (
    "指令: undo/悔棋(仅可撤销上一手)  forfeit/认输  tip/提示  save/退出(保存并暂停)  help/帮助"
)


class BaseGame:
    GAME_TYPE = ""
    GAME_NAME = ""
    SIDE_NAMES = ("先手", "后手")
    HELP_TEXT = COMMON_HELP

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = None
        self.game_id = None
        self.cache = None
        self.current_index = 0
        self.history = []
        self.can_undo = False
        self.started = False
        self.finished = False
        self.suspended = False
        self.winner = None
        self.end_reason = ""
        self.start_time = None
        self.end_time = None

    # ----- properties ----------------------------------------------------
    @property
    def players(self):
        return (self.player1, self.player2)

    @property
    def current_player(self):
        return self.players[self.current_index]

    @property
    def total_moves(self):
        return len(self.history)

    def side_name(self, index):
        return self.SIDE_NAMES[index]

    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    # ----- lifecycle -----------------------------------------------------
    def start(self):
        if self.started:
            return
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        self.cache = MoveCache(self.db_manager, self.game_id)
        self.started = True
        self.log_operation("START", f"{self.player1.name} vs {self.player2.name}")

    def resume(self, game_id, start_time, moves):
        """Restore an unfinished battle by replaying stored (number, coordinate) moves."""
        self.game_id = game_id
        self.start_time = start_time
        self.cache = MoveCache(self.db_manager, game_id)
        self.started = True
        replayed = 0
        for _number, coord in sorted(moves):
            if self.finished:
                break
            try:
                move = self.parse_move(coord)
            except ValueError:
                break
            if not self.is_legal(move):
                break
            self._execute_move(move, coord, record=False)
            replayed += 1
        self.log_operation("RESUME", f"replayed {replayed} moves")
        return replayed

    def log_operation(self, operation_type, details=""):
        if self.game_id is None:
            return
        self.db_manager.add_operation_log(self.game_id, operation_type, time.time(), details)

    def finish(self, winner_index, reason):
        if self.finished:
            return
        self.finished = True
        self.end_reason = reason
        self.end_time = time.time()
        self.winner = self.players[winner_index] if winner_index is not None else None
        if self.cache is not None:
            self.cache.flush()
        sequence = " ".join(entry["coord"] for entry in self.history)
        winner_id = self.winner.player_id if self.winner else None
        self.db_manager.finish_game(
            self.game_id, winner_id, self.end_time, len(self.history), sequence
        )
        self.log_operation("FINISH", f"{reason}; winner={winner_id or 'draw'}")

    def suspend(self):
        if self.cache is not None:
            self.cache.flush()
        self.suspended = True
        self.log_operation("SUSPEND", f"moves={len(self.history)}")

    def result_message(self):
        if self.winner is not None:
            return f"对局结束: {self.winner.name} 获胜（{self.end_reason}）。"
        return f"对局结束: 和棋（{self.end_reason}）。"

    # ----- moves ---------------------------------------------------------
    def make_move(self, text):
        """Validate and play a move given as text. Returns (ok, message)."""
        if not self.started:
            self.start()
        if self.finished:
            return False, "对局已结束。"
        try:
            move = self.parse_move(text)
        except ValueError as exc:
            return False, str(exc)
        if not self.is_legal(move):
            return False, self.illegal_reason(move)
        coord = self.describe_move(move)
        return True, self._execute_move(move, coord, record=True)

    def _execute_move(self, move, coord, record):
        mover = self.current_index
        number = len(self.history) + 1
        timestamp = time.time()
        undo_info = self._do_move(move)
        self.history.append({
            "number": number,
            "coord": coord,
            "move": move,
            "side_index": mover,
            "undo": undo_info,
            "timestamp": timestamp,
        })
        self.can_undo = True
        message = f"第 {number} 手: {self.players[mover].name} 走 {coord}"
        if record:
            self.cache.add(number, coord, timestamp)
            self.log_operation("MOVE", f"{number}:{coord}")
        self.check_outcome(move, mover)
        if self.finished:
            message += "\n" + self.result_message()
        else:
            self.current_index = 1 - mover
            hint = self.post_move_hint(move)
            if hint:
                message += "\n" + hint
        return message

    def undo(self):
        """Undo only the most recent move."""
        if self.finished or not self.can_undo or not self.history:
            return False, "只能悔棋一步，当前没有可悔的棋。"
        entry = self.history.pop()
        self._undo_move(entry["move"], entry["undo"])
        self.current_index = entry["side_index"]
        self.can_undo = False
        if self.cache is not None:
            self.cache.remove_last(entry["number"])
        self.log_operation("UNDO", f"{entry['number']}:{entry['coord']}")
        return True, f"已悔棋: 撤销第 {entry['number']} 手 {entry['coord']}。"

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_index
        winner = 1 - loser
        self.finish(winner, "认输")
        return True, f"{self.players[loser].name} 认输。\n" + self.result_message()

    def tip(self):
        return True, self.get_tip()

    # ----- interactive loop ----------------------------------------------
    def play(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if not self.started:
            self.start()
        output_func(f"=== {self.GAME_NAME} 对局: {self.player1.name} vs {self.player2.name}"
                    f" (对局编号 {self.game_id}) ===")
        output_func(self.HELP_TEXT)
        try:
            while not self.finished:
                output_func(self.render())
                output_func(f"轮到 {self.current_player.name}（{self.side_name(self.current_index)}）"
                            f"走棋，第 {len(self.history) + 1} 手")
                try:
                    text = input_func("请输入走法或指令: ").strip()
                except EOFError:
                    text = "save"
                command = text.lower()
                if command in COMMAND_SAVE:
                    self.suspend()
                    output_func("对局已保存，可通过【继续对局】恢复。")
                    return "suspended"
                if command in COMMAND_UNDO:
                    _, message = self.undo()
                elif command in COMMAND_FORFEIT:
                    _, message = self.forfeit()
                elif command in COMMAND_TIP:
                    _, message = self.tip()
                elif command in COMMAND_HELP:
                    message = self.HELP_TEXT
                elif text == "":
                    message = "输入为空，请输入走法或指令。"
                else:
                    _, message = self.make_move(text)
                output_func(message)
        finally:
            if not self.finished and self.cache is not None:
                self.cache.flush()
        output_func(self.render())
        output_func(self.result_message())
        return "finished"

    # ----- hooks for subclasses -----------------------------------------
    def parse_move(self, text):
        raise NotImplementedError

    def is_legal(self, move):
        raise NotImplementedError

    def illegal_reason(self, move):
        return "非法走法。"

    def describe_move(self, move):
        raise NotImplementedError

    def _do_move(self, move):
        raise NotImplementedError

    def _undo_move(self, move, undo_info):
        raise NotImplementedError

    def check_outcome(self, move, mover_index):
        raise NotImplementedError

    def post_move_hint(self, move):
        return ""

    def get_tip(self):
        return "当前对局不提供提示。"

    def render(self):
        raise NotImplementedError
