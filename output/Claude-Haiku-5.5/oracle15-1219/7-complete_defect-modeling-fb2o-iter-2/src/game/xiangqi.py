"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re

from game.base_game import BaseGame
from game.minimax import MinimaxEvaluator

ROWS = 10
COLUMNS = 9
COLUMN_LETTERS = "abcdefghi"
RED = "R"
BLACK = "B"
TIP_MIN_MOVES = 10
MOVE_PATTERN = re.compile(r"([a-i])([0-9])([a-i])([0-9])")
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
# Row 0 is Black's back rank, row 9 is Red's back rank.
INITIAL_ROWS = [
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".c.....c.",
    ".........",
    "RHEAKAEHR",
]


class XiangqiBoard:
    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for r, text in enumerate(INITIAL_ROWS):
            for c, char in enumerate(text):
                self.grid[r][c] = None if char == "." else char

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["   " + "".join(letter.center(width) for letter in COLUMN_LETTERS)]
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                symbol = PIECE_NAMES[piece] if piece else "+"
                cells.append(symbol.center(width))
            lines.append(f"{r:>2} " + "".join(cells))
            if r == 4:
                lines.append("   " + "楚河".center(self.columns * width) + "  汉界")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"
    P1_COLOR = RED
    P2_COLOR = BLACK

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.evaluator = MinimaxEvaluator(search_depth=2)

    def _create_board(self):
        return XiangqiBoard()

    # ----- piece helpers -----------------------------------------------------
    @staticmethod
    def color_of(piece):
        return RED if piece.isupper() else BLACK

    @staticmethod
    def opposite_color(color):
        return BLACK if color == RED else RED

    @staticmethod
    def _in_range(row, col):
        return 0 <= row < ROWS and 0 <= col < COLUMNS

    @staticmethod
    def _in_palace(red, row, col):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

    def _count_between(self, fr, fc, tr, tc):
        """Counts pieces strictly between two squares on the same rank or file."""
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _cannon_ok(self, fr, fc, tr, tc):
        """Cannon: moves like a chariot without capture; captures by jumping over exactly one screen."""
        if (fr != tr and fc != tc) or (fr == tr and fc == tc):
            return False
        screens = self._count_between(fr, fc, tr, tc)
        target = self.board.grid[tr][tc]
        if target is None:
            return screens == 0
        return screens == 1

    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Movement rule for a single piece, ignoring whether its own king is safe."""
        grid = self.board.grid
        kind = piece.upper()
        red = piece.isupper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(red, tr, tc) and adr + adc == 1
        if kind == "A":
            return self._in_palace(red, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if (adr, adc) != (2, 2):
                return False
            if (red and tr < 5) or (not red and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if (fr != tr and fc != tc) or (fr == tr and fc == tc):
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            return self._cannon_ok(fr, fc, tr, tc)
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLUMNS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def _kings_facing(self):
        """True when both generals stand on the same file with no piece between them."""
        red_king = self.find_king(RED)
        black_king = self.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def is_in_check(self, color):
        king = self.find_king(color)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLUMNS):
                piece = grid[r][c]
                if piece is None or self.color_of(piece) == color:
                    continue
                if self._pattern_ok(piece, r, c, kr, kc):
                    return True
        enemy_king = self.find_king(self.opposite_color(color))
        if enemy_king is not None and enemy_king[1] == kc:
            if self._count_between(enemy_king[0], enemy_king[1], kr, kc) == 0:
                return True
        return False

    def apply_move_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def undo_move_raw(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _leaves_king_in_check(self, fr, fc, tr, tc, color):
        piece, captured = self.apply_move_raw(fr, fc, tr, tc)
        try:
            return self.is_in_check(color)
        finally:
            self.undo_move_raw(fr, fc, tr, tc, piece, captured)

    def _creates_generals_facing(self, fr, fc, tr, tc):
        piece, captured = self.apply_move_raw(fr, fc, tr, tc)
        try:
            return self._kings_facing()
        finally:
            self.undo_move_raw(fr, fc, tr, tc, piece, captured)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement-rule validation: piece geometry, blocking, own-piece capture, generals facing."""
        if not (self._in_range(from_row, from_col) and self._in_range(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and self.color_of(target) == self.color_of(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        # Capturing the opposing king ends the game; it is not subject to the facing rule.
        if target is not None and target.upper() == "K":
            return True
        # Special rule: the two generals may never face each other on an open file.
        return not self._creates_generals_facing(from_row, from_col, to_row, to_col)

    def _is_legal_move(self, from_row, from_col, to_row, to_col):
        """Movement validity plus the rule that one's own king may not be left in check."""
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        target = grid[to_row][to_col]
        # Capturing the opposing king is a winning move; it ends the game.
        if target is not None and target.upper() == "K":
            return True
        return not self._leaves_king_in_check(
            from_row, from_col, to_row, to_col, self.color_of(piece)
        )

    def legal_moves(self, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = self.board.grid[fr][fc]
                if piece is None or self.color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        if self._is_legal_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- coordinates -------------------------------------------------------
    @staticmethod
    def _parse_move(text):
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = ord(match.group(1)) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3)) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _format_move(move):
        fr, fc, tr, tc = move
        return f"{COLUMN_LETTERS[fc]}{fr}{COLUMN_LETTERS[tc]}{tr}"

    # ----- persistence / replay ------------------------------------------------
    def _apply_coordinate(self, coordinate, color):
        move = self._parse_move(coordinate)
        if move is None:
            return False
        fr, fc, tr, tc = move
        piece = self.board.grid[fr][fc]
        if piece is None or self.color_of(piece) != color:
            return False
        if not self._is_legal_move(fr, fc, tr, tc):
            return False
        self.apply_move_raw(fr, fc, tr, tc)
        return True

    # ----- gameplay ---------------------------------------------------------------
    @staticmethod
    def _side_name(color):
        return "红方" if color == RED else "黑方"

    def _show_tip(self, color):
        if len(self.move_records) < TIP_MIN_MOVES:
            print(f"走法提示将在第 {TIP_MIN_MOVES} 手之后开放。")
            return
        move, score = self.evaluator.best_move(self, color)
        if move is None:
            print("当前没有可用走法。")
            return
        print(f"提示：建议走 {self._format_move(move)}（评估分 {score:+.1f}）")

    def _play(self):
        print(f"象棋对局开始：{self.player1.name}(红方) 对 {self.player2.name}(黑方)")
        while not self.finished:
            self._show_board()
            player = self.current_player()
            color = self.current_color()
            if self.is_in_check(color):
                print("当前处于被将军状态！")
            text = input(
                f"{player.name} [{self._side_name(color)}] 请输入走法(如 b2e2)，"
                "或输入 tip(提示) / forfeit(认输) / quit(暂停退出): "
            ).strip()
            command = text.lower()

            if command == "forfeit":
                winner = self.opponent_of(player)
                self._log("forfeit")
                self._finish_battle(winner)
                print(f"{player.name} 认输，{winner.name} 获胜！")
                return "finished"
            if command in ("quit", "exit", "save"):
                self.suspend()
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return "suspended"
            if command == "tip":
                self._show_tip(color)
                continue

            move = self._parse_move(command)
            if move is None:
                print("走法格式错误，请输入如 b2e2 的坐标（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None or self.color_of(piece) != color:
                print("起点没有你的棋子。")
                continue
            if not self._is_legal_move(fr, fc, tr, tc):
                print("该走法不合法。")
                continue

            self.apply_move_raw(fr, fc, tr, tc)
            coordinate = self._format_move(move)
            self._record_move(coordinate, color)
            self._log(f"move {coordinate}")

            opponent_color = self.opposite_color(color)
            if self.find_king(opponent_color) is None:
                self._finish_battle(player)
                self._show_board()
                print(f"吃掉对方将帅！{player.name} 获胜！")
                return "finished"
            if not self.legal_moves(opponent_color):
                result = "将死" if self.is_in_check(opponent_color) else "困毙"
                self._finish_battle(player)
                self._show_board()
                print(f"{result}！{player.name} 获胜！")
                return "finished"
            if self.is_in_check(opponent_color):
                print("将军！")
        return "finished"
