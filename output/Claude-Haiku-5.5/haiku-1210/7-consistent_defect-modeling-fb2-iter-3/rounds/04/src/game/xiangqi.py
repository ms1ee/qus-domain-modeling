"""Chinese chess (xiangqi) battle module and movement rule engine."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LETTERS = "ABCDEFGHI"
TIP_MIN_MOVES = 10
CACHE_INTERVAL = 5
SPACING = {"compact": "", "standard": " ", "expanded": "  "}

RED_SYMBOLS = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
BLACK_SYMBOLS = {"k": "將", "a": "士", "e": "象", "h": "馬", "r": "車", "c": "砲", "p": "卒"}
PIECE_SYMBOLS = {**RED_SYMBOLS, **BLACK_SYMBOLS}

# Row 0 is Black's back rank, row 9 is Red's back rank.
INITIAL_LAYOUT = (
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
)

MOVE_PATTERN = re.compile(r"^([A-Ia-i])([0-9])\s*[-\s]?\s*([A-Ia-i])([0-9])$")

HELP_TEXT = (
    "命令: 走法如 B2-B4 (列A-I, 行0-9) | undo/悔棋 | resign/认输 | "
    "tip/提示 | save/退出 | help/帮助"
)


# ----- coordinate helpers -------------------------------------------------
def square_name(row, col):
    return f"{COLUMN_LETTERS[col]}{row}"


def parse_move(text):
    """Parse 'B2-B4' or 'B2 B4' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    match = MOVE_PATTERN.match(text.strip())
    if not match:
        return None
    fc = COLUMN_LETTERS.index(match.group(1).upper())
    fr = int(match.group(2))
    tc = COLUMN_LETTERS.index(match.group(3).upper())
    tr = int(match.group(4))
    return fr, fc, tr, tc


# ----- rule engine (module level so the AI evaluator can reuse it) -------
def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(row, color):
    return row >= 5 if color == RED else row <= 4


def pieces_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same rank or file."""
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def pattern_ok(grid, fr, fc, tr, tc):
    """Check only the movement pattern of the piece on (fr, fc)."""
    piece = grid[fr][fc]
    if piece is None or (fr == tr and fc == tc):
        return False
    if not (0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    color = piece_color(piece)
    kind = piece.lower()
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "k":  # General: one step inside the palace
        return in_palace(tr, tc, color) and adr + adc == 1
    if kind == "a":  # Advisor: one diagonal step inside the palace
        return in_palace(tr, tc, color) and adr == 1 and adc == 1
    if kind == "e":  # Elephant: two diagonal steps, eye not blocked, no river crossing
        if adr != 2 or adc != 2 or not on_own_side(tr, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "h":  # Horse: L shape, leg not blocked
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        leg_r, leg_c = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
        return grid[leg_r][leg_c] is None
    if kind == "r":  # Chariot: straight line, nothing in between
        if dr != 0 and dc != 0:
            return False
        return pieces_between(grid, fr, fc, tr, tc) == 0
    if kind == "c":  # Cannon: moves freely, captures by jumping exactly one piece
        if dr != 0 and dc != 0:
            return False
        between = pieces_between(grid, fr, fc, tr, tc)
        return between == 1 if target is not None else between == 0
    if kind == "p":  # Soldier: forward; sideways only after crossing the river
        if adr + adc != 1:
            return False
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0:
            return fr <= 4 if color == RED else fr >= 5
        return False
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, RED)
    black_king = find_king(grid, BLACK)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    lo, hi = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(lo + 1, hi))


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == by_color:
                if pattern_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return True
    return is_attacked(grid, king[0], king[1], opponent(color))


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr, fc, tr, tc):
    if not pattern_ok(grid, fr, fc, tr, tc):
        return False
    color = piece_color(grid[fr][fc])
    nxt = apply_move(grid, fr, fc, tr, tc)
    return not in_check(nxt, color) and not kings_face(nxt)


def legal_moves(grid, color):
    moves = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, r, c, tr, tc):
                        moves.append((r, c, tr, tc))
    return moves


# ----- board ---------------------------------------------------------------
def cell_text(piece):
    return PIECE_SYMBOLS[piece] if piece else "+ "


class XiangqiBoard:
    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        """piece None clears the cell. Uppercase = Red, lowercase = Black."""
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SPACING.get(style, " ")
        lines = ["   " + sep.join(ch + " " for ch in COLUMN_LETTERS)]
        for r in range(ROWS):
            lines.append(f"{r:>2} " + sep.join(cell_text(p) for p in self.grid[r]))
            if r == 4:
                lines.append("    楚 河" + " " * 12 + "汉 界")
        return "\n".join(lines)


# ----- game ------------------------------------------------------------------
class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # plays Red, moves first
        self.player2 = player2  # plays Black
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.moves = []
        self.is_in_check = False
        self.is_over = False
        self.winner = None
        self.result = None
        self.game_id = None
        self.start_time = None
        self.status = "ready"
        self.operation_log = []
        self.evaluator = None
        self.last_message = ""
        self._can_undo = False

    # ----- helpers ---------------------------------------------------------
    @property
    def turn_player(self):
        return self.player_for_color(self.turn)

    def player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def color_name(color):
        return "红方" if color == RED else "黑方"

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get("board_style", "standard")

    def move_sequence(self):
        return " ".join(m["notation"] for m in self.moves)

    def get_legal_moves(self, color=None):
        return legal_moves(self.board.grid, color or self.turn)

    def has_legal_moves(self, color=None):
        return bool(self.get_legal_moves(color))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    # ----- moves -------------------------------------------------------------
    def make_move(self, from_row, from_col, to_row, to_col):
        if self.is_over:
            return False
        grid = self.board.grid
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or piece_color(piece) != self.turn:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        captured = self.board.get_piece(to_row, to_col)
        mover = piece_color(piece)
        notation = f"{square_name(from_row, from_col)}-{square_name(to_row, to_col)}"
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.moves.append({
            "from_row": from_row, "from_col": from_col,
            "to_row": to_row, "to_col": to_col,
            "piece": piece, "captured": captured,
            "notation": notation, "color": mover,
            "timestamp": time.time(),
        })
        self._can_undo = True
        self.turn = opponent(mover)
        self.is_in_check = in_check(grid, self.turn)
        self.last_message = "将军！" if self.is_in_check else ""

        if captured in ("K", "k"):
            self._finish(self.player_for_color(mover), "king_captured")
        elif not self.has_legal_moves(self.turn):
            # No legal move: checkmate, or stalemate which loses in xiangqi.
            result = "checkmate" if self.is_in_check else "stalemate"
            self._finish(self.player_for_color(mover), result)
        elif (self.game_id is not None and self.db_manager is not None
              and len(self.moves) % CACHE_INTERVAL == 0):
            self._persist_progress()
        return True

    def undo(self):
        """Undo only the most recent move."""
        if self.is_over or not self._can_undo or not self.moves:
            return False
        last = self.moves.pop()
        self.board.place_piece(last["from_row"], last["from_col"], last["piece"])
        self.board.place_piece(last["to_row"], last["to_col"], last["captured"])
        self.turn = last["color"]
        self.is_in_check = in_check(self.board.grid, self.turn)
        self._can_undo = False
        self.last_message = "已悔棋。"
        self._log("undo", f"undo {last['notation']}")
        return True

    def forfeit(self):
        if self.is_over:
            return False
        loser = self.turn_player
        winner = self.player2 if loser is self.player1 else self.player1
        self._log("forfeit", f"{loser.name} resigned")
        self._finish(winner, "resign")
        return True

    def load_moves(self, notations):
        for token in notations:
            parsed = parse_move(token)
            if parsed is None or not self.make_move(*parsed):
                return False
        return True

    # ----- tips --------------------------------------------------------------
    def show_tip(self):
        """Minimax tip. Only available once the battle has reached its later stage."""
        if len(self.moves) < TIP_MIN_MOVES:
            print(f"局面提示在走满 {TIP_MIN_MOVES} 手后开放（当前 {len(self.moves)} 手）。")
            return
        from game.minimax import MinimaxEvaluator  # local import avoids a circular import
        if self.evaluator is None:
            self.evaluator = MinimaxEvaluator(search_depth=2)
        move, score = self.evaluator.best_move(self.board.grid, self.turn)
        if move is None:
            print("当前没有可行走法。")
            return
        fr, fc, tr, tc = move
        print(f"提示：建议走 {square_name(fr, fc)}-{square_name(tr, tc)}，"
              f"局面评分 {score:+.0f}（以当前行动方为正）。")

    # ----- persistence -------------------------------------------------------
    def _log(self, operation_type, details):
        timestamp = time.time()
        self.operation_log.append({"operation_type": operation_type,
                                   "timestamp": timestamp, "details": details})
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type,
                                              int(timestamp), details)

    def _start_record(self):
        if self.db_manager is None:
            return
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id,
                int(self.start_time))
        else:
            self.db_manager.set_game_status(self.game_id, "in_progress")

    def _persist_progress(self):
        self.db_manager.update_game_progress(
            self.game_id, len(self.moves), self.move_sequence(), int(time.time()))

    def _finish(self, winner, result):
        self.is_over = True
        self.winner = winner
        self.result = result
        self.status = "finished"
        self._can_undo = False
        self._log("finish", f"result={result}; winner={winner.name if winner else '无'}")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id, winner.player_id if winner else None,
                int(time.time()), len(self.moves), self.move_sequence())

    def suspend(self):
        if self.is_over:
            return
        self.status = "interrupted"
        self._log("suspend", "battle suspended")
        if self.game_id is not None and self.db_manager is not None:
            self._persist_progress()
            self.db_manager.mark_game_interrupted(self.game_id, int(time.time()))

    # ----- interaction -------------------------------------------------------
    def render_screen(self):
        lines = [f"中国象棋  红方(帥): {self.player1.name}    黑方(將): {self.player2.name}",
                 self.board.render(self._style())]
        if self.moves:
            last = self.moves[-1]
            lines.append(f"上一手: 第{len(self.moves)}手 {self.color_name(last['color'])} "
                         f"{last['notation']}")
        status = f"当前行动: {self.color_name(self.turn)} ({self.turn_player.name})"
        lines.append(status)
        if self.last_message:
            lines.append(f"提示: {self.last_message}")
        return "\n".join(lines)

    def result_text(self):
        winner = self.winner.name if self.winner else "无"
        if self.result == "resign":
            return f"对局结束：{winner} 获胜（对手认输）。"
        if self.result == "checkmate":
            return f"对局结束：{winner} 将死对方获胜！"
        if self.result == "stalemate":
            return f"对局结束：对方无子可动（困毙），{winner} 获胜。"
        return f"对局结束：{winner} 获胜。"

    def _handle_move_text(self, text):
        parsed = parse_move(text)
        if parsed is None:
            print("走法格式错误！请输入如 B2-B4 或 B2 B4 的格式（列 A-I，行 0-9）。")
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return False
        if piece_color(piece) != self.turn:
            print(f"这不是你的棋子，当前应由{self.color_name(self.turn)}行棋。")
            return False
        if not self.make_move(fr, fc, tr, tc):
            print("该走法不合法（请检查棋子走法、蹩马腿、塞象眼、炮架、将帅照面或是否仍被将军）。")
            return False
        return True

    def play(self):
        if self.is_over:
            return self.winner
        self._start_record()
        self.status = "playing"
        print(HELP_TEXT)
        while not self.is_over:
            print(self.render_screen())
            try:
                text = input(f"{self.turn_player.name} 请走子: ")
            except EOFError:
                self.suspend()
                return None
            command = text.strip().lower()
            if not command:
                continue
            if command in ("undo", "悔棋"):
                if not self.undo():
                    print("只能撤销最近一步棋，且上一步已撤销或对局已结束。")
            elif command in ("resign", "forfeit", "认输"):
                self.forfeit()
            elif command in ("tip", "提示"):
                self.show_tip()
            elif command in ("help", "帮助", "?"):
                print(HELP_TEXT)
            elif command in ("save", "quit", "exit", "退出", "暂停"):
                self.suspend()
                print("对局已保存，可在 Continue Battle 中继续。")
                return None
            else:
                self._handle_move_text(text)
        print(self.render_screen())
        print(self.result_text())
        return self.winner
