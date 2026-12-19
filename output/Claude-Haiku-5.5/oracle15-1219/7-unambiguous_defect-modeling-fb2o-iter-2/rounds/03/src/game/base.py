"""Shared battle flow for board games: moves, undo, forfeit, logging and persistence."""

import json
import time

SNAPSHOT_INTERVAL = 5
COMMAND_HELP = "可用命令: undo(悔棋)  forfeit(认输)  tip(提示)  exit(保存并返回菜单)"
RESULT_TEXT = {
    "win": "五连获胜",
    "checkmate": "将死获胜",
    "stalemate": "困毙获胜",
    "forfeit": "对方认输",
    "draw": "和棋",
}


class BaseBattle:
    """Common state machine for a two-player board game battle.

    Subclasses provide board creation, move parsing, validation, application
    and post-move evaluation hooks.
    """

    GAME_TYPE = ""
    GAME_NAME = ""
    SIDES = ()
    SIDE_NAMES = {}

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.moves = []
        self.move_sides = []
        self.current_side = self.SIDES[0]
        self.finished = False
        self.suspended = False
        self.winner = None
        self.result = None
        self.can_undo = False
        self.operation_log = []
        self._started = False
        self.board = self._create_board()

    # ----- hooks for subclasses -----

    def _create_board(self):
        raise NotImplementedError

    def _parse_move(self, text):
        raise NotImplementedError

    def _check_move(self, payload, side):
        """Return an error message string, or None when the move is legal."""
        raise NotImplementedError

    def _payload_to_notation(self, payload):
        raise NotImplementedError

    def _apply_notation(self, notation, side):
        raise NotImplementedError

    def _after_move(self, payload, side):
        """Return None to continue, or (winner_side or None, result) to finish."""
        raise NotImplementedError

    def _tip_text(self):
        return None

    def _render_board(self):
        return self.board.render(self.display_style())

    # ----- common helpers -----

    def display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def opponent(self, side):
        return self.SIDES[1] if side == self.SIDES[0] else self.SIDES[0]

    def player_for_side(self, side):
        return self.player1 if side == self.SIDES[0] else self.player2

    def _error(self, message):
        print("错误: %s" % message)
        return False

    def _log(self, action, details=""):
        timestamp = time.time()
        self.operation_log.append((timestamp, action, details))
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, action, details, timestamp)

    def _rebuild_board(self):
        self.board = self._create_board()
        for notation, side in zip(self.moves, self.move_sides):
            self._apply_notation(notation, side)

    def cache_snapshot(self):
        """Persist the current move list as a recoverable snapshot."""
        if self.db_manager is None or self.game_id is None:
            return
        state = json.dumps(
            {"game_type": self.GAME_TYPE, "moves": self.moves},
            ensure_ascii=False,
        )
        self.db_manager.save_snapshot(self.game_id, len(self.moves), " ".join(self.moves), state)

    # ----- lifecycle -----

    def start(self):
        if self._started:
            return
        self.start_time = time.time()
        self._started = True
        if self.db_manager is not None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
            )
        self._log("start", "%s vs %s" % (self.player1.name, self.player2.name))

    def restore(self, game_id, start_time, notations):
        """Rebuild an unfinished battle from a recorded move list."""
        self.game_id = game_id
        self.start_time = start_time
        self._started = True
        self.moves = []
        self.move_sides = []
        self.current_side = self.SIDES[0]
        self.board = self._create_board()
        for notation in notations:
            side = self.current_side
            self._apply_notation(notation, side)
            self.moves.append(notation)
            self.move_sides.append(side)
            self.current_side = self.opponent(side)
        self.can_undo = False
        self._log("restore", "moves=%d" % len(self.moves))

    def process_move(self, text):
        """Parse, validate and apply one move. Returns True when applied."""
        if self.finished:
            return self._error("对局已结束")
        # Persist the battle from its first action even if start() was never called.
        self.start()
        payload = self._parse_move(text)
        if payload is None:
            return self._error("走法格式错误，请重新输入")
        side = self.current_side
        problem = self._check_move(payload, side)
        if problem:
            return self._error(problem)
        notation = self._payload_to_notation(payload)
        self._apply_notation(notation, side)
        self.moves.append(notation)
        self.move_sides.append(side)
        self.can_undo = True
        self._log("move", "%s:%s" % (side, notation))
        outcome = self._after_move(payload, side)
        if outcome is not None:
            winner_side, result = outcome
            self._finish(winner_side, result)
        else:
            self.current_side = self.opponent(side)
        if not self.finished and len(self.moves) % SNAPSHOT_INTERVAL == 0:
            self.cache_snapshot()
        return True

    def undo(self):
        """Undo only the most recent move."""
        if self.finished:
            return self._error("对局已结束，无法悔棋")
        if not self.moves:
            return self._error("当前没有可撤销的走法")
        if not self.can_undo:
            return self._error("只能撤销最近一步走法")
        undone = self.moves.pop()
        side = self.move_sides.pop()
        self.current_side = side
        self._rebuild_board()
        self.can_undo = False
        self._log("undo", "%s:%s" % (side, undone))
        self.cache_snapshot()
        print("已撤销走法 %s" % undone)
        return True

    def forfeit(self):
        if self.finished:
            return self._error("对局已结束")
        self.start()
        loser = self.current_side
        self._log("forfeit", loser)
        self._finish(self.opponent(loser), "forfeit")
        return True

    def suspend(self):
        """Save progress and leave the battle unfinished for later recovery."""
        if self.finished or self.suspended:
            return
        self.suspended = True
        self.cache_snapshot()
        self._log("suspend", "moves=%d" % len(self.moves))

    def _finish(self, winner_side, result):
        self.finished = True
        self.end_time = time.time()
        self.result = result
        self.winner = self.player_for_side(winner_side) if winner_side is not None else None
        self._log("finish", "result=%s" % result)
        if self.db_manager is not None and self.game_id is not None:
            winner_id = self.winner.player_id if self.winner is not None else None
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                self.end_time,
                len(self.moves),
                " ".join(self.moves),
                result=result,
            )

    def handle_command(self, text):
        stripped = text.strip()
        lowered = stripped.lower()
        if not stripped:
            self._error("输入不能为空")
        elif lowered in ("undo", "悔棋"):
            self.undo()
        elif lowered in ("forfeit", "resign", "认输"):
            self.forfeit()
        elif lowered in ("exit", "save", "退出"):
            self.suspend()
        elif lowered in ("tip", "提示"):
            self.show_tip()
        else:
            self.process_move(stripped)

    def show_tip(self):
        message = self._tip_text()
        print(message if message else "当前对局不提供提示功能")

    def _announce_result(self):
        if self.winner is None:
            print("对局结束: 和棋")
            return
        print("对局结束: %s 胜出 (%s)" % (self.winner.name, RESULT_TEXT.get(self.result, self.result)))

    # ----- main loop -----

    def run(self):
        """Run the interactive battle loop. Returns the result string or None."""
        if not self._started:
            self.start()
        print("\n===== %s对局 =====" % self.GAME_NAME)
        print("%s (%s)  vs  %s (%s)" % (
            self.player1.name, self.SIDE_NAMES[self.SIDES[0]],
            self.player2.name, self.SIDE_NAMES[self.SIDES[1]],
        ))
        print(COMMAND_HELP)
        while not self.finished and not self.suspended:
            print(self._render_board())
            side = self.current_side
            print("当前轮到: %s - %s" % (self.player_for_side(side).name, self.SIDE_NAMES[side]))
            try:
                text = input("请输入走法: ")
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                break
            self.handle_command(text)
        if self.finished:
            print(self._render_board())
            self._announce_result()
        else:
            print("对局已保存，可在【继续对局】中恢复。")
        return self.result
