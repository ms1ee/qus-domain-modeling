"""Chinese chess (Xiangqi) battle module on a 9x10 board."""

import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MOVE_RE = re.compile(r"([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)")
TOKEN_RE = re.compile(r"(\d),(\d)>(\d),(\d)")
VALUES = {"K": 10000, "R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100}
MATE_SCORE = 100000
OFFSETS = (
    (-2, -2), (-2, 2), (2, -2), (2, 2),
    (-2, -1), (-2, 1), (2, -1), (2, 1),
    (-1, -2), (-1, 2), (1, -2), (1, 2),
    (-1, -1), (-1, 1), (1, -1), (1, 1),
    (-1, 0), (1, 0), (0, -1), (0, 1),
)


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == BLACK:
        return 0 <= row <= 2
    return 7 <= row <= 9


def nearby_offset_targets(row, col):
    """Knight, elephant, advisor, king and soldier offsets from (row, col)."""
    return [(row + dr, col + dc) for dr, dc in OFFSETS
            if in_bounds(row + dr, col + dc)]


class XiangqiBoard:
    """10x9 board. grid[0] is Black's back rank, grid[9] is Red's back rank."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for col, ch in enumerate(back):
            self.grid[0][col] = ch.lower()
            self.grid[9][col] = ch
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join("abcdefghi")]
        for r in range(ROWS):
            cells = sep.join(self.grid[r][c] or "+" for c in range(COLS))
            lines.append(f"{r:>2} {cells}")
            if r == 4:
                lines.append("   ───── 楚 河 ───────── 汉 界 ─────")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    def _reset_board(self):
        self.board = XiangqiBoard()

    # ----- basic helpers -------------------------------------------------
    def _current_color(self):
        return RED if len(self.moves) % 2 == 0 else BLACK

    def _label(self, color):
        return "红方" if color == RED else "黑方"

    @staticmethod
    def _square_name(row, col):
        return f"{'abcdefghi'[col]}{row}"

    def _token(self, fr, fc, tr, tc):
        return f"{fr},{fc}>{tr},{tc}"

    def _parse_move_text(self, text):
        match = MOVE_RE.fullmatch(text.strip())
        if not match:
            return None
        fc = "abcdefghi".index(match.group(1).lower())
        fr = int(match.group(2))
        tc = "abcdefghi".index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            lo, hi = sorted((fc, tc))
            for c in range(lo + 1, hi):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            lo, hi = sorted((fr, tr))
            for r in range(lo + 1, hi):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    # ----- movement rules ------------------------------------------------
    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Check the movement geometry of a piece, ignoring check and own-piece captures."""
        grid = self.board.grid
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        color = color_of(piece)
        kind = piece.upper()
        if kind == "K":
            return in_palace(tr, tc, color) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if color == RED and tr < 5:
                return False
            if color == BLACK and tr > 4:
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
                return False
            if adr == 2:
                leg = (fr + dr // 2, fc)
            else:
                leg = (fr, fc + dc // 2)
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            crossed = fr <= 4 if color == RED else fr >= 5
            if dr == forward and dc == 0:
                return True
            if crossed and dr == 0 and adc == 1:
                return True
            return False
        return False

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            # No king on the board: nothing can be attacked, so not in check.
            return False
        if self._kings_face():
            return True
        kr, kc = king
        enemy = opposite(color)
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and color_of(piece) == enemy and piece.upper() != "K":
                    if self._pattern_ok(piece, r, c, kr, kc):
                        return True
        return False

    def _is_legal_for_piece(self, from_row, from_col, to_row, to_col):
        """Full legality of a move for the piece on the start square (no turn check)."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and color_of(target) == color_of(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        color = color_of(piece)
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            return not self._in_check(color)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """A move is valid when the piece belongs to the side to move and is legal."""
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None or color_of(piece) != self._current_color():
            return False
        return self._is_legal_for_piece(from_row, from_col, to_row, to_col)

    def _candidates(self, row, col):
        targets = set(nearby_offset_targets(row, col))
        for c in range(COLS):
            targets.add((row, c))
        for r in range(ROWS):
            targets.add((r, col))
        targets.discard((row, col))
        return [(r, c) for r, c in targets if in_bounds(r, c)]

    def _legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and color_of(piece) == color:
                    for tr, tc in self._candidates(r, c):
                        if self._is_legal_for_piece(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _has_legal_moves(self, color):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece and color_of(piece) == color:
                    for tr, tc in self._candidates(r, c):
                        if self._is_legal_for_piece(r, c, tr, tc):
                            return True
        return False

    # ----- move application ----------------------------------------------
    def _make_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        token = self._token(fr, fc, tr, tc)
        self.moves.append(token)
        return token

    def _apply_token(self, token):
        match = TOKEN_RE.fullmatch(token.strip())
        if not match:
            return False
        fr, fc, tr, tc = (int(g) for g in match.groups())
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        self._make_move(fr, fc, tr, tc)
        return True

    def _raw_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _raw_undo(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ----- minimax (tips only) ------------------------------------------
    def _evaluate(self, root_color):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = VALUES[kind]
                if kind == "P":
                    crossed = r <= 4 if color_of(piece) == RED else r >= 5
                    if crossed:
                        value += 50
                score += value if color_of(piece) == root_color else -value
        return score

    def _minimax(self, depth, maximizing, root_color, alpha, beta):
        if depth == 0:
            return self._evaluate(root_color)
        color = root_color if maximizing else opposite(root_color)
        moves = self._legal_moves(color)
        if not moves:
            if self._in_check(color):
                return -MATE_SCORE if color == root_color else MATE_SCORE
            return 0
        if maximizing:
            value = -float("inf")
            for fr, fc, tr, tc in moves:
                captured = self._raw_move(fr, fc, tr, tc)
                value = max(value, self._minimax(depth - 1, False, root_color, alpha, beta))
                self._raw_undo(fr, fc, tr, tc, captured)
                alpha = max(alpha, value)
                if beta <= alpha:
                    break
        else:
            value = float("inf")
            for fr, fc, tr, tc in moves:
                captured = self._raw_move(fr, fc, tr, tc)
                value = min(value, self._minimax(depth - 1, True, root_color, alpha, beta))
                self._raw_undo(fr, fc, tr, tc, captured)
                beta = min(beta, value)
                if beta <= alpha:
                    break
        return value

    def best_move(self, color, depth=2):
        """Minimax suggestion used only for tips, never for computer play."""
        best = None
        best_score = -float("inf")
        for fr, fc, tr, tc in self._legal_moves(color):
            captured = self._raw_move(fr, fc, tr, tc)
            score = self._minimax(depth - 1, False, color, -float("inf"), float("inf"))
            self._raw_undo(fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best = (fr, fc, tr, tc)
        return best

    def show_tip(self):
        best = self.best_move(self._current_color(), depth=2)
        if best is None:
            print("当前没有可行走法。")
            return
        fr, fc, tr, tc = best
        print(f"提示（极小化极大搜索，仅供参考）: "
              f"{self._square_name(fr, fc)}{self._square_name(tr, tc)}")

    # ----- presentation & main loop --------------------------------------
    def render(self):
        print("\n" + "=" * 44)
        print(f"中国象棋 | 第 {len(self.moves) + 1} 手 | "
              f"红方(大写): {self.player1.name}  黑方(小写): {self.player2.name}")
        print(self.board.render(self.config.board_style))
        last = self.moves[-1] if self.moves else "无"
        print(f"上一手: {last}")

    def _print_help(self):
        print("走法格式: 起点列字母+行号 终点列字母+行号，例如 b2b4（列a-i，行0-9）。")
        print("命令: tip 提示 | undo 悔棋(仅上一手) | forfeit 认输 | save 保存退出 | help 帮助")

    def play(self):
        while not self.finished:
            self.render()
            color = self._current_color()
            player = self.current_player()
            if self._in_check(color):
                print("⚠ 你的将/帅正被将军！")
            text = self._read(
                f"[{self._label(color)} {player.name}] 走法 / tip / undo / forfeit / save / help: "
            ).strip()
            cmd = text.lower()
            if cmd in ("save", "quit", "exit", "q"):
                self.suspend()
                return "suspended"
            if cmd == "undo":
                self.undo()
                continue
            if cmd in ("forfeit", "giveup"):
                self.forfeit()
                continue
            if cmd == "tip":
                self.show_tip()
                continue
            if cmd in ("help", "h", "?"):
                self._print_help()
                continue
            move = self._parse_move_text(text)
            if move is None:
                print("输入格式错误：请使用如 b2b4 的格式（列a-i，行0-9）。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None or color_of(piece) != color:
                print("起点没有属于你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法：请检查棋子走法、蹩马腿/塞象眼，或是否使己方被将军/王帅照面。")
                continue
            self._make_move(fr, fc, tr, tc)
            token = self.moves[-1]
            self.undo_available = True
            self._log("move", f"{token} by {player.name}")
            self._after_move()
            next_color = self._current_color()
            if not self._has_legal_moves(next_color):
                reason = "checkmate" if self._in_check(next_color) else "stalemate"
                self.render()
                self._finalize(player, reason)
                continue
            if self._in_check(next_color):
                print("将军！")
        return "finished"
