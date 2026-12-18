"""Chinese Chess (Xiangqi) battle module."""
import re

from game.base import BaseGame

ROWS = 10
COLS = 9
FILE_LABELS = "abcdefghi"
PIECE_TYPES = "KAEHRCP"
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
MATE_SCORE = 100000
HELP_TEXT = (
    "命令: 走法(如 b2e2 表示从 b2 到 e2) | tip 提示 | resign 认输 | save 保存退出"
)


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank.

    Uppercase = Red, lowercase = Black. K king, A advisor, E elephant, H horse,
    R chariot, C cannon, P soldier.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        back = "RHEAKAEHR"
        for col, code in enumerate(back):
            self.grid[0][col] = code.lower()
            self.grid[9][col] = code
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            return False
        if piece is None or piece == "":
            self.grid[row][col] = None
            return True
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_TYPES:
            raise ValueError(f"invalid xiangqi piece: {piece!r}")
        self.grid[row][col] = piece
        return True

    def get_piece(self, row, col):
        if not self.in_bounds(row, col):
            return None
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == "red" else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def render(self, style="standard"):
        spacer = {"compact": "", "standard": " ", "expanded": "  "}.get(style, " ")
        lines = ["   " + spacer.join(FILE_LABELS)]
        for r in range(ROWS):
            cells = [self.grid[r][c] or "·" for c in range(COLS)]
            lines.append(f"{r:>2} " + spacer.join(cells))
            if r == 4:
                lines.append("   ~~~~~~~~~~~  楚 河      汉 界  ~~~~~~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseGame):
    """Two-player Chinese Chess. player1 plays Red and moves first."""

    GAME_TYPE = "xiangqi"
    MOVE_PATTERN = re.compile(r"^\s*([a-iA-I])\s*([0-9])\s*[-,\s]?\s*([a-iA-I])\s*([0-9])\s*$")

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.current_color = "red"
        self.history = []
        self.end_reason = None
        self._root_color = None

    # ----- helpers -----
    @staticmethod
    def _color_of(piece):
        return "red" if piece.isupper() else "black"

    def _player_of(self, color):
        return self.player1 if color == "red" else self.player2

    @staticmethod
    def _opponent(color):
        return "black" if color == "red" else "red"

    def get_current_player(self):
        return self._player_of(self.current_color)

    @staticmethod
    def _format_cell(row, col):
        return f"{FILE_LABELS[col]}{row}"

    def _format_move(self, fr, fc, tr, tc):
        return self._format_cell(fr, fc) + self._format_cell(tr, tc)

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = self.MOVE_PATTERN.match(text)
        if not match:
            return None
        fc = FILE_LABELS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILE_LABELS.index(match.group(3).lower())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    @staticmethod
    def _in_palace(row, col, red):
        if red:
            return 7 <= row <= 9 and 3 <= col <= 5
        return 0 <= row <= 2 and 3 <= col <= 5

    def _count_between(self, fr, fc, tr, tc):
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

    def _kings_face(self):
        red_king = self.board.find_king("red")
        black_king = self.board.find_king("black")
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    # ----- movement rules -----
    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement rules of each piece, ignoring whether one's own king is exposed."""
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        red = piece.isupper()
        if target is not None and target.isupper() == red:
            return False
        kind = piece.upper()
        dr = tr - fr
        dc = tc - fc
        adr = abs(dr)
        adc = abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if adr == 2 and adc == 1:
                leg = (fr + dr // 2, fc)
            elif adr == 1 and adc == 2:
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if red else 1
            crossed = fr <= 4 if red else fr >= 5
            if dc == 0 and dr == forward:
                return True
            return crossed and dr == 0 and adc == 1
        return False

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return False
        kr, kc = king
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or self._color_of(piece) == color:
                    continue
                if self._pseudo_legal(r, c, kr, kc):
                    return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check for a move (piece rules + own king safety)."""
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None or (from_row, from_col) == (to_row, to_col):
            return False
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        color = self._color_of(piece)
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            illegal = self._kings_face() or self._in_check(color)
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return not illegal

    def legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or self._color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- applying moves -----
    def _apply_move(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.history.append((fr, fc, tr, tc, captured, piece))
        self.current_color = self._opponent(self._color_of(piece))
        return self._format_move(fr, fc, tr, tc)

    def _check_end(self):
        """After a move, the side to move loses if it has no legal moves."""
        if self.legal_moves(self.current_color):
            return False
        self.end_reason = "将死" if self._in_check(self.current_color) else "困毙"
        return True

    def make_move(self, fr, fc, tr, tc):
        """Apply a move for the current player. Returns True if accepted."""
        if self.finished:
            return False
        if not (self.board.in_bounds(fr, fc) and self.board.in_bounds(tr, tc)):
            return False
        piece = self.board.get_piece(fr, fc)
        if piece is None or self._color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover = self.get_current_player()
        text = self._apply_move(fr, fc, tr, tc)
        self._record_move(text)
        if self._check_end():
            self._finish(mover)
        return True

    def _replay_move(self, text):
        parsed = self._parse_move(text)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None or self._color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover = self.get_current_player()
        self._apply_move(fr, fc, tr, tc)
        if self._check_end():
            self.finished = True
            self.winner = mover
        return True

    # ----- minimax (tips only, never plays a move) -----
    def evaluate(self):
        """Material evaluation: positive favours Red."""
        score = 0.0
        for row in self.board.grid:
            for piece in row:
                if piece is None:
                    continue
                value = PIECE_VALUES.get(piece.upper(), 0)
                score += value if piece.isupper() else -value
        return score

    def _evaluate_for_root(self):
        score = self.evaluate()
        return score if self._root_color == "red" else -score

    def _push(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        prev = self.current_color
        self.current_color = self._opponent(prev)
        return piece, captured, prev

    def _pop(self, move, state):
        fr, fc, tr, tc = move
        piece, captured, prev = state
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.current_color = prev

    def _minimax(self, depth, alpha, beta):
        color = self.current_color
        if depth == 0:
            return self._evaluate_for_root()
        moves = self.legal_moves(color)
        if not moves:
            # side to move is checkmated / stalemated and loses
            return -MATE_SCORE if color == self._root_color else MATE_SCORE
        maximize = color == self._root_color
        best = float("-inf") if maximize else float("inf")
        for move in moves:
            state = self._push(move)
            score = self._minimax(depth - 1, alpha, beta)
            self._pop(move, state)
            if maximize:
                best = max(best, score)
                alpha = max(alpha, best)
            else:
                best = min(best, score)
                beta = min(beta, best)
            if beta <= alpha:
                break
        return best

    def get_tip(self, depth=2):
        """Suggest the best move for the side to move using minimax. Returns (text, score) or None."""
        root = self.current_color
        moves = self.legal_moves(root)
        if not moves:
            return None
        previous_root = self._root_color
        self._root_color = root
        best_move = None
        best_score = float("-inf")
        try:
            for move in moves:
                state = self._push(move)
                score = self._minimax(depth - 1, float("-inf"), float("inf"))
                self._pop(move, state)
                if score > best_score:
                    best_score = score
                    best_move = move
        finally:
            self._root_color = previous_root
        fr, fc, tr, tc = best_move
        return self._format_move(fr, fc, tr, tc), best_score

    # ----- presentation and interaction -----
    def show_board(self, output_func=print):
        output_func(f"红方(大写): {self.player1.name}    黑方(小写): {self.player2.name}")
        output_func(self.board.render(self.board_style()))
        output_func("棋子: 红 K帅 A仕 E相 H马 R车 C炮 P兵 | 黑 k将 a士 e象 h马 r车 c炮 p卒")
        side = "红方" if self.current_color == "red" else "黑方"
        output_func(f"当前走棋: {side} {self.get_current_player().name}")
        if self._in_check(self.current_color):
            output_func("将军！")

    def play(self, input_func=input, output_func=print):
        """Run the interactive battle loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_game()
        output_func("对局开始！" + HELP_TEXT)
        while not self.finished:
            self.show_board(output_func)
            side = "红" if self.current_color == "red" else "黑"
            raw = input_func(f"[{self.get_current_player().name}({side})] 请输入走法: ").strip()
            command = raw.lower()
            if command in ("save", "exit", "quit", "保存退出", "退出"):
                self.suspend()
                output_func("对局已保存，可通过【继续对局】恢复。")
                return "suspended"
            if command in ("resign", "认输", "forfeit"):
                self.forfeit()
                continue
            if command in ("tip", "提示"):
                tip = self.get_tip()
                if tip is None:
                    output_func("当前无可用走法。")
                else:
                    output_func(f"提示: 建议走 {tip[0]} (局面评估 {tip[1]:+.1f}，相对当前走棋方)")
                continue
            parsed = self._parse_move(raw)
            if parsed is None:
                output_func("走法格式错误，请使用如 b2e2 的格式（列 a-i，行 0-9）。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                output_func("起点没有棋子。")
                continue
            if self._color_of(piece) != self.current_color:
                output_func("该棋子不属于当前走棋方。")
                continue
            if not self.make_move(fr, fc, tr, tc):
                output_func("走法不合法，请重新输入。")

        self.show_board(output_func)
        if self.winner is not None:
            output_func(f"对局结束({self.end_reason or '认输'})，胜者：{self.winner.name}")
        else:
            output_func("对局结束，和棋。")
        return "finished"
