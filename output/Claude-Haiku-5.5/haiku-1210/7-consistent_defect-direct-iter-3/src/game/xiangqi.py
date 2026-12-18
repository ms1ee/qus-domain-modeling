"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "abcdefghi"
SAVE_INTERVAL = 5
MATE_SCORE = 100000
EMPTY_MARK = "."

PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}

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


def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, color):
    """True when a piece at `row` has crossed the river from its owner's point of view."""
    if color == RED:
        return row <= 4
    return row >= 5


def square_name(row, col):
    return f"{COL_LETTERS[col]}{row}"


def move_notation(from_row, from_col, to_row, to_col):
    return square_name(from_row, from_col) + square_name(to_row, to_col)


def parse_move_text(text):
    """Parse 'b2b4', 'b2 b4' or 'b2-b4' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    compact = re.sub(r"[\s\-]", "", text.lower())
    match = re.fullmatch(r"([a-i])([0-9])([a-i])([0-9])", compact)
    if match is None:
        return None
    return (
        int(match.group(2)),
        COL_LETTERS.index(match.group(1)),
        int(match.group(4)),
        COL_LETTERS.index(match.group(3)),
    )


class XiangqiBoard:
    """10x9 grid. grid[row][col] holds a piece code or None for empty."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            for r, line in enumerate(INITIAL_LAYOUT):
                for c, ch in enumerate(line):
                    if ch != ".":
                        self.grid[r][c] = ch

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_bounds(row, col):
            raise ValueError("position out of bounds")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"invalid piece code: {piece}")
        self.grid[row][col] = piece

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def iter_pieces(self, color=None):
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    continue
                if color is None or piece_color(piece) == color:
                    yield r, c, piece

    def copy(self):
        clone = XiangqiBoard(empty=True)
        clone.grid = [row[:] for row in self.grid]
        return clone

    def render(self, style="standard"):
        lines = []
        if style != "compact":
            lines.append("   " + " ".join(COL_LETTERS))
        for r in range(ROWS):
            if r == 5:
                lines.append("     楚 河        汉 界")
            cells = [self.grid[r][c] or EMPTY_MARK for c in range(COLS)]
            lines.append(f"{r:>2} " + " ".join(cells))
        if style == "expanded":
            lines.append("大写=红方, 小写=黑方:")
            lines.append("K帅 A仕 E相 H马 R车 C炮 P兵 | k将 a士 e象 h马 r车 c炮 p卒")
        return "\n".join(lines)


def count_between(board, fr, fc, tr, tc):
    """Number of pieces strictly between two squares on the same row or column."""
    if fr == tr:
        lo, hi = sorted((fc, tc))
        return sum(1 for c in range(lo + 1, hi) if board.get_piece(fr, c) is not None)
    if fc == tc:
        lo, hi = sorted((fr, tr))
        return sum(1 for r in range(lo + 1, hi) if board.get_piece(r, fc) is not None)
    return 0


def pattern_allows(board, fr, fc, tr, tc):
    """Check the piece's own movement pattern (no king-safety check)."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = board.get_piece(fr, fc)
    if piece is None:
        return False
    color = piece_color(piece)
    target = board.get_piece(tr, tc)
    if target is not None and piece_color(target) == color:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, color)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, color)
    if kind == "E":
        if not (adr == 2 and adc == 2):
            return False
        if board.get_piece(fr + dr // 2, fc + dc // 2) is not None:
            return False
        return not crossed_river(tr, color)
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg = (fr + dr // 2, fc)
        else:
            leg = (fr, fc + dc // 2)
        return board.get_piece(leg[0], leg[1]) is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return count_between(board, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = count_between(board, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and crossed_river(fr, color):
            return True
        return False
    return False


def kings_face(board):
    """True when both generals are on the same file with no piece between them."""
    red_king = board.find_king(RED)
    black_king = board.find_king(BLACK)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(board, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_in_check(board, color):
    king = board.find_king(color)
    if king is None:
        return True
    if kings_face(board):
        return True
    kr, kc = king
    enemy = opposite(color)
    for r, c, _ in board.iter_pieces(enemy):
        if pattern_allows(board, r, c, kr, kc):
            return True
    return False


def apply_move(board, fr, fc, tr, tc):
    piece = board.get_piece(fr, fc)
    clone = board.copy()
    clone.place_piece(tr, tc, piece)
    clone.place_piece(fr, fc, None)
    return clone


def legal_move(board, fr, fc, tr, tc):
    """Pattern-valid and does not leave the mover's general exposed."""
    if not pattern_allows(board, fr, fc, tr, tc):
        return False
    color = piece_color(board.get_piece(fr, fc))
    return not is_in_check(apply_move(board, fr, fc, tr, tc), color)


def generate_legal_moves(board, color):
    moves = []
    for r, c, _ in list(board.iter_pieces(color)):
        for tr in range(ROWS):
            for tc in range(COLS):
                if legal_move(board, r, c, tr, tc):
                    moves.append((r, c, tr, tc))
    return moves


def has_legal_move(board, color):
    for r, c, _ in list(board.iter_pieces(color)):
        for tr in range(ROWS):
            for tc in range(COLS):
                if legal_move(board, r, c, tr, tc):
                    return True
    return False


def evaluate_material(board, perspective):
    score = 0
    for r, c, piece in board.iter_pieces():
        value = PIECE_VALUES.get(piece.upper(), 0)
        if piece.upper() == "P" and crossed_river(r, piece_color(piece)):
            value += 10
        score += value if piece_color(piece) == perspective else -value
    return score


class XiangqiGame:
    """A two-player Xiangqi match. Constructing it does not start or read input."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1  # Red, moves first
        self.player2 = player2  # Black
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.side_players = {RED: player1, BLACK: player2}
        self.current_color = RED
        self.history = []
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.end_time = None
        self.is_over = False
        self.winner = None
        self.result = None
        self._unsaved_moves = 0

    # ----- rules ----------------------------------------------------------

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement-pattern validity of the piece on the source square."""
        return pattern_allows(self.board, from_row, from_col, to_row, to_col)

    def _is_legal_move(self, from_row, from_col, to_row, to_col):
        return legal_move(self.board, from_row, from_col, to_row, to_col)

    def has_legal_moves(self, color=None):
        return has_legal_move(self.board, self.current_color if color is None else color)

    def is_in_check(self, color=None):
        return is_in_check(self.board, self.current_color if color is None else color)

    # ----- helpers --------------------------------------------------------

    def _log(self, message):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {message}")

    def _color_name(self, color):
        return "红方" if color == RED else "黑方"

    def move_sequence_text(self):
        return ",".join(
            move_notation(fr, fc, tr, tc) for fr, fc, tr, tc, _, _ in self.history
        )

    def ensure_game_record(self):
        if self.start_time is None:
            self.start_time = time.time()
        if self.db_manager is None or self.game_id is not None:
            return self.game_id
        self.game_id = self.db_manager.create_game_record(
            self.GAME_TYPE, self.player1.player_id, self.player2.player_id, self.start_time
        )
        return self.game_id

    def save_progress(self):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_progress(self.game_id, len(self.history), self.move_sequence_text())
        self._unsaved_moves = 0

    def _finish(self, winner_color, result):
        self.is_over = True
        self.result = result
        self.winner = self.side_players[winner_color] if winner_color else None
        self.end_time = time.time()
        if self.winner is not None:
            self._log(f"对局结束：{self.winner.name} 获胜 ({result})")
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                self.winner.player_id if self.winner else None,
                self.end_time,
                len(self.history),
                self.move_sequence_text(),
            )
        self._unsaved_moves = 0

    # ----- actions --------------------------------------------------------

    def make_move(self, from_row, from_col, to_row, to_col):
        if self.is_over:
            return False, "对局已结束。"
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False, "坐标越界。"
        piece = self.board.get_piece(from_row, from_col)
        if piece is None:
            return False, "起点没有棋子。"
        mover = self.current_color
        if piece_color(piece) != mover:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "该走法不符合此棋子的走法规则。"
        next_board = apply_move(self.board, from_row, from_col, to_row, to_col)
        if is_in_check(next_board, mover):
            return False, "此走法会使己方将帅被攻击（或将帅照面）。"

        captured = self.board.get_piece(to_row, to_col)
        self.board = next_board
        self.history.append((from_row, from_col, to_row, to_col, piece, captured))
        self._unsaved_moves += 1
        notation = move_notation(from_row, from_col, to_row, to_col)
        msg = f"{self._color_name(mover)}{self.side_players[mover].name} 走子 {notation}"
        if captured is not None:
            msg += f"，吃掉 {PIECE_NAMES[captured]}"
        self._log(msg)

        self.current_color = opposite(mover)
        if not has_legal_move(self.board, self.current_color):
            if is_in_check(self.board, self.current_color):
                self._finish(mover, "win")
                return True, msg + "  将死！对局结束。"
            self._finish(mover, "win")
            return True, msg + "  困毙（无子可动），对方判负，对局结束。"

        if is_in_check(self.board, self.current_color):
            msg += "  将军！"
        if self._unsaved_moves >= SAVE_INTERVAL:
            self.save_progress()
        return True, msg

    def forfeit(self):
        if self.is_over:
            return False, "对局已结束。"
        loser = self.current_color
        winner = opposite(loser)
        self._log(f"{self.side_players[loser].name} 认输")
        self._finish(winner, "forfeit")
        return True, f"{self.side_players[loser].name} 认输，{self.side_players[winner].name} 获胜。"

    def _minimax(self, board, color, depth, perspective):
        if depth <= 0:
            return evaluate_material(board, perspective)
        moves = generate_legal_moves(board, color)
        if not moves:
            return -MATE_SCORE if color == perspective else MATE_SCORE
        scores = [
            self._minimax(apply_move(board, fr, fc, tr, tc), opposite(color), depth - 1, perspective)
            for fr, fc, tr, tc in moves
        ]
        return max(scores) if color == perspective else min(scores)

    def get_tip(self, depth=2):
        """Advisory tip from a depth-2 minimax search. Returns ((fr,fc,tr,tc), score) or None.

        The search is used only to suggest moves to a human; it never plays a side.
        """
        if self.is_over:
            return None
        best_move, best_score = None, None
        for fr, fc, tr, tc in generate_legal_moves(self.board, self.current_color):
            child = apply_move(self.board, fr, fc, tr, tc)
            score = self._minimax(child, opposite(self.current_color), depth - 1, self.current_color)
            if best_score is None or score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        if best_move is None:
            return None
        return best_move, best_score

    def load_moves(self, sequence_text):
        """Replay a stored move sequence (used when continuing a battle)."""
        count = 0
        for token in (sequence_text or "").split(","):
            parsed = parse_move_text(token)
            if parsed is None:
                break
            ok, _ = self.make_move(*parsed)
            if not ok:
                break
            count += 1
        return count

    # ----- display and loop -----------------------------------------------

    def render_board(self):
        style = self.config_manager.get_board_style() if self.config_manager else "standard"
        return self.board.render(style)

    def _show_board(self):
        player = self.side_players[self.current_color]
        print(self.render_board())
        print(f"当前走棋: {self._color_name(self.current_color)} {player.name}  已走 {len(self.history)} 步")

    def run(self):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        self.ensure_game_record()
        print(f"象棋对局开始: {self.player1.name} (红方) vs {self.player2.name} (黑方)")
        while not self.is_over:
            self._show_board()
            try:
                raw = input("请输入走法(如 b2b4)，t提示，r认输，h帮助，exit存档返回> ")
            except EOFError:
                raw = "exit"
            cmd = raw.strip().lower()
            if cmd == "exit":
                self.save_progress()
                print("对局已存档，返回主菜单。")
                return "suspended"
            if cmd == "":
                continue
            if cmd in ("h", "help", "?"):
                print("走法格式: 列字母a-i + 行号0-9，起点与终点，如 b2b4（行号0在上方，红方在下方）。")
                print("t: 查看提示；r: 认输；exit: 存档返回。")
                continue
            if cmd == "t":
                tip = self.get_tip()
                if tip is None:
                    print("暂无可用提示。")
                else:
                    (fr, fc, tr, tc), score = tip
                    print(f"提示走法: {move_notation(fr, fc, tr, tc)} (评估分数 {score})")
                continue
            if cmd == "r":
                _, msg = self.forfeit()
                print(msg)
                continue
            parsed = parse_move_text(raw)
            if parsed is None:
                print("走法格式错误，请输入如 b2b4 的走法。")
                continue
            _, msg = self.make_move(*parsed)
            print(msg)
        self._show_board()
        print(f"对局结束，结果: {self.result}")
        return "finished"
