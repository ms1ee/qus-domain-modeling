"""Chinese Chess (Xiangqi) battle module."""
import re
from dataclasses import dataclass

from game.base_game import BaseGame


@dataclass
class TacticalEvaluation:
    score: float
    suggested_move: str


class XiangqiBoard:
    """10 rows x 9 columns board. grid[0] is Black's back rank, grid[9] is Red's back rank.

    Uppercase codes are Red pieces, lowercase codes are Black pieces.
    K/k king, A/a advisor, E/e elephant, H/h horse, R/r chariot, C/c cannon, P/p soldier.
    """

    ROWS = 10
    COLS = 9
    COLUMN_LABELS = "abcdefghi"
    VALID_CODES = set("KAEHRCPkaehrcp")
    SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "    "}
    INITIAL_LAYOUT = (
        ("r", "h", "e", "a", "k", "a", "e", "h", "r"),
        (None, None, None, None, None, None, None, None, None),
        (None, "c", None, None, None, None, None, "c", None),
        ("p", None, "p", None, "p", None, "p", None, "p"),
        (None, None, None, None, None, None, None, None, None),
        (None, None, None, None, None, None, None, None, None),
        ("P", None, "P", None, "P", None, "P", None, "P"),
        (None, "C", None, None, None, None, None, "C", None),
        (None, None, None, None, None, None, None, None, None),
        ("R", "H", "E", "A", "K", "A", "E", "H", "R"),
    )

    def __init__(self):
        self.grid = [list(row) for row in self.INITIAL_LAYOUT]

    def reset(self):
        self.grid = [list(row) for row in self.INITIAL_LAYOUT]

    def is_inside(self, row, col):
        return 0 <= row < self.ROWS and 0 <= col < self.COLS

    def place_piece(self, row, col, piece):
        """Place a piece; piece None clears the cell."""
        if not self.is_inside(row, col):
            raise ValueError("position out of range")
        if piece is None:
            self.grid[row][col] = None
            return
        if piece not in self.VALID_CODES:
            raise ValueError("unknown piece code: %r" % (piece,))
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = self.SEPARATORS.get(style, self.SEPARATORS["standard"])
        lines = ["   " + "".join(label + sep for label in self.COLUMN_LABELS).rstrip()]
        for r in range(self.ROWS):
            if r == 5:
                lines.append("   " + "楚 河".center(len(self.COLUMN_LABELS) * len(sep) + 4)
                             + "  汉 界")
            cells = []
            for c in range(self.COLS):
                piece = self.grid[r][c]
                cells.append((piece if piece else "+") + sep)
            lines.append("%2d " % r + "".join(cells).rstrip())
        return "\n".join(lines)

    def legend(self):
        return ("红方: 帅K 仕A 相E 马H 车R 炮C 兵P    "
                "黑方: 将k 士a 象e 马h 车r 炮c 卒p")


class XiangqiGame(BaseGame):
    """Interactive Xiangqi battle. Red moves first (Red is player1)."""

    GAME_TYPE = "xiangqi"
    MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")
    PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
    WIN_SCORE = 100000
    TIP_MIN_MOVES = 10
    HELP_TEXT = (
        "命令: 移动格式如 h2e2 (列字母+行号 -> 列字母+行号)\n"
        "      tip 提示(最近10步后可用)  resign 认输  save 保存并返回菜单  help 帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.current_color = "R"

    # ----- piece helpers -----
    @staticmethod
    def _color_of(piece):
        return "R" if piece.isupper() else "B"

    @staticmethod
    def _opposite(color):
        return "B" if color == "R" else "R"

    def _player_of(self, color):
        return self.player1 if color == "R" else self.player2

    @staticmethod
    def _in_palace(row, col, red):
        if not 3 <= col <= 5:
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _path_count(self, fr, fc, tr, tc):
        """Number of pieces strictly between two squares on the same row or column."""
        grid = self.board.grid
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _piece_can_move(self, piece, fr, fc, tr, tc):
        """Movement rule engine for one piece (does not check own-piece capture or check)."""
        if (fr, fc) == (tr, tc) or not self.board.is_inside(tr, tc):
            return False
        grid = self.board.grid
        dr, dc = tr - fr, tc - fc
        red = piece.isupper()
        kind = piece.upper()
        if kind == "K":
            return self._in_palace(tr, tc, red) and abs(dr) + abs(dc) == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and abs(dr) == 1 and abs(dc) == 1
        if kind == "E":
            if abs(dr) != 2 or abs(dc) != 2:
                return False
            if (tr >= 5) != red:  # elephants may not cross the river
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (abs(dr), abs(dc)) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (abs(dr), abs(dc)) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._path_count(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            screens = self._path_count(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return screens == 0
            return screens == 1
        if kind == "P":
            forward = -1 if red else 1
            crossed = fr <= 4 if red else fr >= 5
            if dr == forward and dc == 0:
                return True
            if crossed and dr == 0 and abs(dc) == 1:
                return True
            return False
        return False

    def _find_king(self, color):
        code = "K" if color == "R" else "k"
        for r in range(XiangqiBoard.ROWS):
            for c in range(XiangqiBoard.COLS):
                if self.board.grid[r][c] == code:
                    return (r, c)
        return None

    def _kings_face(self):
        red_king = self._find_king("R")
        black_king = self._find_king("B")
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._path_count(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(XiangqiBoard.ROWS):
            for c in range(XiangqiBoard.COLS):
                piece = grid[r][c]
                if piece and self._color_of(piece) != color:
                    if self._piece_can_move(piece, r, c, kr, kc):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check of a move for the piece on the source square."""
        if not (self.board.is_inside(from_row, from_col) and self.board.is_inside(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and target.isupper() == piece.isupper():
            return False
        if not self._piece_can_move(piece, from_row, from_col, to_row, to_col):
            return False
        color = self._color_of(piece)
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self._kings_face() and not self._in_check(color)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target
        return legal

    def _generate_legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(XiangqiBoard.ROWS):
            for c in range(XiangqiBoard.COLS):
                piece = grid[r][c]
                if piece is None or self._color_of(piece) != color:
                    continue
                for tr in range(XiangqiBoard.ROWS):
                    for tc in range(XiangqiBoard.COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def has_legal_move(self, color):
        """Stalemate check: a side with no legal move loses."""
        return bool(self._generate_legal_moves(color))

    def _token(self, fr, fc, tr, tc):
        labels = XiangqiBoard.COLUMN_LABELS
        return "%s%d%s%d" % (labels[fc], fr, labels[tc], tr)

    def _parse_token(self, text):
        if not isinstance(text, str):
            return None
        match = self.MOVE_PATTERN.match(text.strip().lower())
        if not match:
            return None
        labels = XiangqiBoard.COLUMN_LABELS
        fc = labels.index(match.group(1))
        fr = int(match.group(2))
        tc = labels.index(match.group(3))
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def apply_move_token(self, token):
        parsed = self._parse_token(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.grid[fr][fc] if self.board.is_inside(fr, fc) else None
        if piece is None or self._color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.current_color = self._opposite(self.current_color)
        return True

    # ----- minimax evaluation (tips only) -----
    def evaluate(self):
        """Material and soldier-position score from Red's perspective."""
        score = 0.0
        grid = self.board.grid
        for r in range(XiangqiBoard.ROWS):
            for c in range(XiangqiBoard.COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                red = piece.isupper()
                value = self.PIECE_VALUES[kind]
                if kind == "P" and ((red and r <= 4) or (not red and r >= 5)):
                    value += 30
                if kind in ("H", "C") and 2 <= c <= 6:
                    value += 5
                score += value if red else -value
        return score

    def _make(self, move):
        fr, fc, tr, tc = move
        captured = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = self.board.grid[fr][fc]
        self.board.grid[fr][fc] = None
        return captured

    def _unmake(self, move, captured):
        fr, fc, tr, tc = move
        self.board.grid[fr][fc] = self.board.grid[tr][tc]
        self.board.grid[tr][tc] = captured

    def _minimax(self, depth, color):
        """Plain minimax returning a score from Red's perspective."""
        if depth <= 0:
            return self.evaluate()
        moves = self._generate_legal_moves(color)
        if not moves:
            return -self.WIN_SCORE if color == "R" else self.WIN_SCORE
        maximizing = color == "R"
        best = float("-inf") if maximizing else float("inf")
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, self._opposite(color))
            self._unmake(move, captured)
            best = max(best, score) if maximizing else min(best, score)
        return best

    def suggest_move(self, depth=2):
        """Best move for the side to move using minimax. Returns TacticalEvaluation or None."""
        color = self.current_color
        moves = self._generate_legal_moves(color)
        if not moves:
            return None
        maximizing = color == "R"
        best_move = None
        best_score = None
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, self._opposite(color))
            self._unmake(move, captured)
            if best_score is None or (maximizing and score > best_score) or \
                    (not maximizing and score < best_score):
                best_score, best_move = score, move
        return TacticalEvaluation(best_score, self._token(*best_move))

    # ----- interactive loop -----
    def _print_board(self):
        print(self.board.render(self.display_style))

    def run(self):
        """Interactive battle loop. Returns the battle result string."""
        self.ensure_record()
        print("\n中国象棋对局开始: %s (红方) vs %s (黑方)" % (self.player1.name, self.player2.name))
        print(self.board.legend())
        print(self.HELP_TEXT)
        while not self.finished:
            self._print_board()
            player = self._player_of(self.current_color)
            side = "红方" if self.current_color == "R" else "黑方"
            if self._in_check(self.current_color):
                print("当前处于被将军状态！")
            try:
                text = input("[%s · %s] 请走棋: " % (player.name, side)).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self.suspend()
                return "suspended"
            if not text:
                continue
            command = text.lower()
            if command in ("help", "h", "?"):
                print(self.HELP_TEXT)
                continue
            if command in ("save", "quit", "exit"):
                self.suspend()
                print("对局已保存，可通过'继续对局'恢复。")
                return "suspended"
            if command == "tip":
                if len(self.moves) < self.TIP_MIN_MOVES:
                    print("提示功能在对局进行到最近10步之后提供。")
                else:
                    evaluation = self.suggest_move()
                    if evaluation is None:
                        print("当前无合法走法。")
                    else:
                        print("提示: 建议走 %s (局面评分 %.0f，红方视角)"
                              % (evaluation.suggested_move, evaluation.score))
                continue
            if command in ("resign", "forfeit"):
                opponent = self._player_of(self._opposite(self.current_color))
                print("%s 认输，%s 获胜。" % (player.name, opponent.name))
                self.log("forfeit", "%s resigned" % player.name)
                self.finish(opponent, "forfeit")
                break
            parsed = self._parse_token(text)
            if parsed is None:
                print("输入无效：请使用如 h2e2 的格式(列 a-i，行 0-9)。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
                continue
            if self._color_of(piece) != self.current_color:
                print("这不是你的棋子。")
                continue
            token = self._token(fr, fc, tr, tc)
            if not self._is_valid_move(fr, fc, tr, tc):
                print("该走法不合规则（棋子走法、阻挡、将帅照面或被将军）。")
                continue
            self.apply_move_token(token)
            self.record_move(token)
            if not self.has_legal_move(self.current_color):
                self._print_board()
                if self._in_check(self.current_color):
                    print("将死！%s 获胜。" % player.name)
                else:
                    print("困毙（无子可动）！%s 获胜。" % player.name)
                self.finish(player, "win")
                break
            if self._in_check(self.current_color):
                print("将军！")
        if self.finished:
            self._print_board()
        return self.result
