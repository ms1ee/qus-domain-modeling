"""Chinese chess (xiangqi) battle module on a 9x10 board."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
RED = "R"
BLACK = "B"
COL_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)([a-iA-I])(\d)$")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MINIMAX_DEPTH = 2
MATE_SCORE = 100000
EMPTY_SYMBOL = "."
SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
HELP_TEXT = (
    "走法: 起点列行+终点列行, 如 b2e2 (列a-i, 行0-9, 行0为黑方底线, 行9为红方底线)\n"
    "u=悔棋(仅上一步)  t=提示  s=保存并返回菜单  q=认输  h=帮助"
)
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


class XiangqiBoard:
    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def load_initial_layout(self):
        for r, line in enumerate(INITIAL_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch


class XiangqiGame(BaseGame):
    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.board.load_initial_layout()
        self.captured_stack = []
        self._layout_loaded = True

    def load_initial_position(self):
        """Ensures the standard opening layout is present (idempotent)."""
        if not self._layout_loaded:
            self.board.load_initial_layout()
            self._layout_loaded = True

    def restore(self, game_id, saved_moves):
        self.load_initial_position()
        super().restore(game_id, saved_moves)

    # ----- basic helpers -----
    @staticmethod
    def _color_of(piece):
        return RED if piece.isupper() else BLACK

    @staticmethod
    def _opposite(color):
        return BLACK if color == RED else RED

    @staticmethod
    def _in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    @staticmethod
    def _in_palace(row, col, color):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _own_side(row, color):
        if color == RED:
            return row >= 5
        return row <= 4

    def current_color(self):
        return RED if len(self.moves) % 2 == 0 else BLACK

    def _player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    def _path_count(self, fr, fc, tr, tc):
        """Counts pieces strictly between two squares on a straight line."""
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

    def _find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return (r, c)
        return None

    # ----- movement rules -----
    def _is_pseudo_move(self, fr, fc, tr, tc):
        """Movement rules only (no turn, no check legality)."""
        if not (self._in_bounds(fr, fc) and self._in_bounds(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        color = self._color_of(piece)
        target = grid[tr][tc]
        if target is not None and self._color_of(target) == color:
            return False

        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":  # general: one step orthogonally inside palace
            return adr + adc == 1 and self._in_palace(tr, tc, color)
        if kind == "A":  # advisor: one step diagonally inside palace
            return adr == 1 and adc == 1 and self._in_palace(tr, tc, color)
        if kind == "E":  # elephant: two steps diagonally, eye not blocked, stays on own side
            if not (adr == 2 and adc == 2):
                return False
            if not self._own_side(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":  # horse: L-shape, leg not blocked
            if (adr, adc) not in ((2, 1), (1, 2)):
                return False
            if adr == 2:
                leg_r, leg_c = fr + dr // 2, fc
            else:
                leg_r, leg_c = fr, fc + dc // 2
            return grid[leg_r][leg_c] is None
        if kind == "R":  # chariot: straight line, no pieces in between
            if not (dr == 0 or dc == 0):
                return False
            return self._path_count(fr, fc, tr, tc) == 0
        if kind == "C":  # cannon: moves like chariot, captures jumping exactly one screen
            if not (dr == 0 or dc == 0):
                return False
            between = self._path_count(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":  # soldier: forward; sideways only after crossing the river
            if color == RED:
                forward = dr == -1 and dc == 0
                crossed = fr <= 4
            else:
                forward = dr == 1 and dc == 0
                crossed = fr >= 5
            if forward:
                return True
            return crossed and dr == 0 and adc == 1
        return False

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return captured

    def _revert(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_attacked(self, row, col, by_color):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and self._color_of(piece) == by_color:
                    if self._is_pseudo_move(r, c, row, col):
                        return True
        return False

    def _in_check(self, color):
        king = self._find_king(color)
        if king is None:
            return False
        return self._is_attacked(king[0], king[1], self._opposite(color))

    def _kings_face(self):
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._path_count(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def _is_legal_move_for(self, fr, fc, tr, tc):
        """Pseudo-legal move that does not leave own general in check or facing the enemy general."""
        if not self._is_pseudo_move(fr, fc, tr, tc):
            return False
        piece = self.board.grid[fr][fc]
        color = self._color_of(piece)
        captured = self._apply(fr, fc, tr, tc)
        legal = not self._in_check(color) and not self._kings_face()
        self._revert(fr, fc, tr, tc, piece, captured)
        return legal

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Validates movement rules and check rules (turn order is enforced by the game loop)."""
        if not (self._in_bounds(from_row, from_col) and self._in_bounds(to_row, to_col)):
            return False
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            return False
        return self._is_legal_move_for(from_row, from_col, to_row, to_col)

    def generate_legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or self._color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_legal_move_for(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def has_legal_moves(self, color):
        return len(self.generate_legal_moves(color)) > 0

    # ----- move recording -----
    def _apply_and_record(self, move):
        fr, fc, tr, tc = move
        captured = self._apply(fr, fc, tr, tc)
        self.moves.append((fr, fc, tr, tc))
        self.captured_stack.append(captured)

    def _replay(self, move):
        self._apply_and_record(tuple(move))

    def _undo_last(self, move):
        fr, fc, tr, tc = move
        piece = self.board.grid[tr][tc]
        captured = self.captured_stack.pop()
        self._revert(fr, fc, tr, tc, piece, captured)

    def _format_move(self, move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        match = MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    # ----- evaluation and tips (minimax, advisory only) -----
    def _evaluate(self):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is not None:
                    value = PIECE_VALUES[piece.upper()]
                    score += value if self._color_of(piece) == RED else -value
        return score

    def _minimax(self, depth, color, alpha, beta):
        if depth == 0:
            return self._evaluate()
        moves = self.generate_legal_moves(color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        if color == RED:
            value = float("-inf")
            for fr, fc, tr, tc in moves:
                piece = self.board.grid[fr][fc]
                captured = self._apply(fr, fc, tr, tc)
                score = self._minimax(depth - 1, BLACK, alpha, beta)
                self._revert(fr, fc, tr, tc, piece, captured)
                value = max(value, score)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = float("inf")
        for fr, fc, tr, tc in moves:
            piece = self.board.grid[fr][fc]
            captured = self._apply(fr, fc, tr, tc)
            score = self._minimax(depth - 1, RED, alpha, beta)
            self._revert(fr, fc, tr, tc, piece, captured)
            value = min(value, score)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def suggest_tip(self):
        """Returns ((fr, fc, tr, tc), score) for the best move found by minimax, or None."""
        color = self.current_color()
        moves = self.generate_legal_moves(color)
        if not moves:
            return None
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            piece = self.board.grid[fr][fc]
            captured = self._apply(fr, fc, tr, tc)
            score = self._minimax(MINIMAX_DEPTH - 1, self._opposite(color), float("-inf"), float("inf"))
            self._revert(fr, fc, tr, tc, piece, captured)
            better = (
                best_score is None
                or (color == RED and score > best_score)
                or (color == BLACK and score < best_score)
            )
            if better:
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    # ----- display -----
    def render_board(self, style=None):
        style = style or self.config.get_board_style()
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.grid[r][c]
                cells.append(EMPTY_SYMBOL if piece is None else piece)
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~~ 楚 河 ~~~~~~~~~ 漢 界 ~~~~~~~~~")
        return "\n".join(lines)

    def _show_status(self):
        color = self.current_color()
        player = self._player_for_color(color)
        print()
        print(self.render_board())
        side = "红方(大写)" if color == RED else "黑方(小写)"
        print(f"第 {len(self.moves) + 1} 手 | 轮到: {player.name} [{side}]")
        if self._in_check(color):
            print("当前方被将军!")

    # ----- main loop -----
    def run(self):
        self.load_initial_position()
        self.start_session()
        while True:
            self._show_status()
            color = self.current_color()
            player = self._player_for_color(color)
            text = input(
                f"[{player.name}] 走法 / u悔棋 / t提示 / s保存退出 / q认输 / h帮助: "
            ).strip()
            command = text.lower()

            if command == "s":
                self.save_state()
                print("对局已保存, 可通过“继续对局”恢复。")
                return "suspended"
            if command == "u":
                if self.undo():
                    print("已悔棋 (仅可撤销上一步)。")
                else:
                    print("当前无法悔棋: 只能撤销上一步操作。")
                continue
            if command == "q":
                confirm = input("确认认输? (y/n): ").strip().lower()
                if confirm != "y":
                    continue
                opponent = self.opponent_of(player)
                self.forfeit(player)
                print(f"{player.name} 认输, {opponent.name} 获胜。")
                return "finished"
            if command == "h":
                print(HELP_TEXT)
                continue
            if command == "t":
                tip = self.suggest_tip()
                if tip is None:
                    print("暂无可用走法。")
                else:
                    print(f"提示: 建议走 {self._format_move(tip[0])} (评估值 {tip[1]})")
                continue

            move = self._parse_move(text)
            if move is None:
                print("走法格式错误, 应形如 b2e2 (列a-i, 行0-9)。")
                continue
            piece = self.board.grid[move[0]][move[1]]
            if piece is None or self._color_of(piece) != color:
                print("该位置不是当前方的棋子, 请重新输入。")
                continue
            if not self._is_valid_move(*move):
                print("非法走法: 请检查棋子走法、阻挡、是否使己方被将军或将帅照面。")
                continue

            self._apply_and_record(move)
            self.can_undo = True
            self._after_move()

            opponent_color = self._opposite(color)
            if not self.has_legal_moves(opponent_color):
                self.finish(player)
                print(f"将死! {player.name} 获胜。")
                return "finished"
            if self._in_check(opponent_color):
                print("将军!")
