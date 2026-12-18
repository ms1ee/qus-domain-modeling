"""Gomoku (five-in-a-row) battle module."""
import re

from game.base import BaseGame

EMPTY = 0
BLACK = 1
WHITE = 2
SIZE = 15
COLS = "ABCDEFGHIJKLMNO"
SYMBOLS = {EMPTY: "+", BLACK: "●", WHITE: "○"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
_POS_RE = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")
_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}


class GomokuBoard:
    def __init__(self, size=SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def in_bounds(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        self.grid[row][col] = EMPTY if piece in (None, EMPTY) else piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_empty(self, row, col):
        return self.in_bounds(row, col) and self.grid[row][col] == EMPTY

    def is_full(self):
        return all(cell != EMPTY for row in self.grid for cell in row)

    def render(self, style="standard"):
        sep = _SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLS[: self.size])]
        for r in range(self.size):
            cells = [SYMBOLS[self.grid[r][c]] for c in range(self.size)]
            lines.append(f"{r + 1:>2} " + sep.join(cells))
        return "\n".join(lines)


class GomokuGame(BaseGame):
    GAME_TYPE = "gomoku"
    HELP_TEXT = (
        "输入落子坐标（列字母A-O + 行号1-15，如 A10）；指令：悔棋/认输/提示/保存退出/帮助"
    )

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = GomokuBoard()
        self.last_move = None

    # ----- basic helpers -----
    def _side_name(self, turn):
        return "黑子●" if turn == 0 else "白子○"

    def _piece_for_turn(self, turn):
        return BLACK if turn == 0 else WHITE

    def _parse_position(self, text):
        if not isinstance(text, str):
            return None
        m = _POS_RE.match(text.strip())
        if not m:
            return None
        col = COLS.index(m.group(1).upper())
        num = int(m.group(2))
        if not 1 <= num <= SIZE:
            return None
        return (num - 1, col)

    def _is_valid_move(self, row, col):
        return self.board.is_empty(row, col)

    # ----- DFS line analysis -----
    def _walk(self, row, col, dr, dc, color, visited):
        """Depth-first walk along one direction; returns (same-colour run length, open ends)."""
        r, c = row + dr, col + dc
        if not self.board.in_bounds(r, c) or (r, c) in visited:
            return 0, 0
        cell = self.board.grid[r][c]
        if cell == color:
            visited.add((r, c))
            count, opens = self._walk(r, c, dr, dc, color, visited)
            return count + 1, opens
        if cell == EMPTY:
            return 0, 1
        return 0, 0

    def _line_stats(self, row, col, color):
        stats = []
        for dr, dc in DIRECTIONS:
            visited = {(row, col)}
            fwd, fo = self._walk(row, col, dr, dc, color, visited)
            back, bo = self._walk(row, col, -dr, -dc, color, visited)
            stats.append((1 + fwd + back, fo + bo))
        return stats

    def _check_win(self, row, col):
        color = self.board.grid[row][col]
        if color == EMPTY:
            return False
        return any(total >= 5 for total, _ in self._line_stats(row, col, color))

    @staticmethod
    def _pattern_score(total, opens):
        if total >= 5:
            return 100000
        if total == 4:
            return 50000 if opens >= 2 else (8000 if opens == 1 else 0)
        if total == 3:
            return 5000 if opens >= 2 else (600 if opens == 1 else 0)
        if total == 2:
            return 300 if opens >= 2 else (20 if opens == 1 else 0)
        return 0

    def _pattern_total(self, row, col, color):
        return sum(self._pattern_score(t, o) for t, o in self._line_stats(row, col, color))

    def _threat_message(self, row, col, color):
        """Pre-check of threatening lines through (row, col)."""
        messages = []
        for total, opens in self._line_stats(row, col, color):
            if total >= 5:
                messages.append("五连")
            elif total == 4 and opens >= 2:
                messages.append("活四")
            elif total == 4 and opens == 1:
                messages.append("冲四")
            elif total == 3 and opens >= 2:
                messages.append("活三")
        return "、".join(messages) if messages else None

    def _near_stone(self, row, col, dist=2):
        for r in range(max(0, row - dist), min(SIZE, row + dist + 1)):
            for c in range(max(0, col - dist), min(SIZE, col + dist + 1)):
                if self.board.grid[r][c] != EMPTY:
                    return True
        return False

    # ----- moves -----
    def _place(self, row, col, turn):
        color = self._piece_for_turn(turn)
        self.board.place_piece(row, col, color)
        self.last_move = (row, col)
        self._record_move(f"{COLS[col]}{row + 1}", {"row": row, "col": col}, turn)

    def _handle_move_input(self, text):
        pos = self._parse_position(text)
        if pos is None:
            print("坐标格式错误，请输入如 A10 的坐标（列 A-O，行 1-15）。")
            return
        row, col = pos
        if not self._is_valid_move(row, col):
            print("该位置已有棋子，请重新选择。")
            return
        mover = self.turn
        mover_player = self.players[mover]
        self._place(row, col, mover)
        self._log(f"{mover_player.name} 落子 {COLS[col]}{row + 1}")
        threat = self._threat_message(row, col, self._piece_for_turn(mover))
        if threat:
            print(f"提示：{mover_player.name} 形成 {threat}。")
        if self._check_win(row, col):
            self._conclude(mover_player, f"五子连珠！{mover_player.name} 获胜！")
        elif self.board.is_full():
            self._conclude(None, "棋盘已满，和棋。")

    def _apply_token(self, token):
        pos = self._parse_position(token)
        if pos is None:
            return False
        row, col = pos
        if not self._is_valid_move(row, col):
            return False
        mover = self.turn
        self._place(row, col, mover)
        if self._check_win(row, col):
            self.finished = True
            self.winner = self.players[mover]
        elif self.board.is_full():
            self.finished = True
        return True

    def _revert_board(self, undo_data):
        self.board.place_piece(undo_data["row"], undo_data["col"], EMPTY)
        self.last_move = None

    def _show_tip(self):
        if self.finished:
            return
        me = self._piece_for_turn(self.turn)
        opp = WHITE if me == BLACK else BLACK
        center = SIZE // 2
        best, best_score = None, -1.0
        for r in range(SIZE):
            for c in range(SIZE):
                if not self.board.is_empty(r, c) or not self._near_stone(r, c):
                    continue
                score = (self._pattern_total(r, c, me)
                         + 0.9 * self._pattern_total(r, c, opp)
                         - 0.01 * (abs(r - center) + abs(c - center)))
                if score > best_score:
                    best, best_score = (r, c), score
        if best is None:
            best = (center, center) if self.board.is_empty(center, center) else None
        if best is None:
            print("暂无建议落子位置。")
            return
        row, col = best
        print(f"建议落子：{COLS[col]}{row + 1}")
