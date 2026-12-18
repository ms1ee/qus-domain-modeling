"""Chinese Chess (Xiangqi) battle module: 9x10 board, 16 piece rules, check and stalemate, minimax tips."""
from game.base_game import BaseBattle

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
BACK_RANK = ("R", "H", "E", "A", "K", "A", "E", "H", "R")
PIECE_VALUES = {"K": 0, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
DISPLAY_RED = {"K": "帥", "A": "仕", "E": "相", "H": "傌", "R": "俥", "C": "炮", "P": "兵"}
DISPLAY_BLACK = {"K": "將", "A": "士", "E": "象", "H": "馬", "R": "車", "C": "砲", "P": "卒"}
MATE_SCORE = 100000
SEARCH_DEPTH = 2


def is_red(piece):
    return piece.isupper()


def in_palace(row, col, red):
    if not (3 <= col <= 5):
        return False
    if red:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        lo, hi = sorted((fc, tc))
        for c in range(lo + 1, hi):
            if grid[fr][c] is not None:
                count += 1
    else:
        lo, hi = sorted((fr, tr))
        for r in range(lo + 1, hi):
            if grid[r][fc] is not None:
                count += 1
    return count


def piece_move_allowed(grid, fr, fc, tr, tc):
    """Pure movement-pattern check for the piece at (fr, fc) moving to (tr, tc)."""
    if not (0 <= fr < ROWS and 0 <= fc < COLS and 0 <= tr < ROWS and 0 <= tc < COLS):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = is_red(piece)
    if target is not None and is_red(target) == red:
        return False
    kind = piece.upper()
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)

    if kind == "K":
        return in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if (red and tr < 5) or ((not red) and tr > 4):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_r, leg_c = fr + dr // 2, fc
        else:
            leg_r, leg_c = fr, fc + dc // 2
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if red else 1
        crossed = fr <= 4 if red else fr >= 5
        if dr == forward and dc == 0:
            return True
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.upper() == "K" and is_red(piece) == red:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    lo, hi = sorted((red_king[0], black_king[0]))
    for r in range(lo + 1, hi):
        if grid[r][red_king[1]] is not None:
            return False
    return True


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and is_red(piece) == by_red:
                if piece_move_allowed(grid, r, c, row, col):
                    return True
    return False


def is_in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return True
    if kings_face(grid):
        return True
    return is_attacked(grid, king[0], king[1], not red)


def apply_to_copy(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def leaves_in_check(grid, fr, fc, tr, tc, red):
    return is_in_check(apply_to_copy(grid, (fr, fc, tr, tc)), red)


def legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if piece_move_allowed(grid, fr, fc, tr, tc) and not leaves_in_check(grid, fr, fc, tr, tc, red):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Material plus a small bonus for crossed soldiers; positive favours Red."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P":
                if is_red(piece) and r <= 4:
                    value += 5
                elif not is_red(piece) and r >= 5:
                    value += 5
            score += value if is_red(piece) else -value
    return score


def minimax(grid, depth, red_to_move):
    """Plain minimax returning the score from Red's perspective."""
    if depth == 0:
        return evaluate(grid)
    moves = legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE if red_to_move else MATE_SCORE
    scores = [minimax(apply_to_copy(grid, m), depth - 1, not red_to_move) for m in moves]
    return max(scores) if red_to_move else min(scores)


def parse_xiangqi_move(text):
    """Parse 'e6-e5' / 'e6e5' / 'e6 e5' into (from_row, from_col, to_row, to_col)."""
    if not isinstance(text, str):
        return None
    s = text.strip().lower().replace("-", "").replace(" ", "")
    if len(s) != 4:
        return None
    fc = COL_LETTERS.find(s[0])
    tc = COL_LETTERS.find(s[2])
    if fc < 0 or tc < 0 or not s[1].isdigit() or not s[3].isdigit():
        return None
    fr = int(s[1])
    tr = int(s[3])
    if fr >= ROWS or tr >= ROWS:
        return None
    return fr, fc, tr, tc


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"


class XiangqiBoard:
    """9 columns x 10 rows. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for c, kind in enumerate(BACK_RANK):
            self.grid[9][c] = kind
            self.grid[0][c] = kind.lower()
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for c in (0, 2, 4, 6, 8):
            self.grid[6][c] = "P"
            self.grid[3][c] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def _cell_text(piece, expanded):
        if expanded:
            if piece is None:
                return "+   "
            name = DISPLAY_RED[piece] if is_red(piece) else DISPLAY_BLACK[piece.upper()]
            return f"{name}  "
        if piece is None:
            return "+ "
        return f"{piece} "

    def render(self, style="standard"):
        labels = style != "compact"
        expanded = style == "expanded"
        prefix = "   " if labels else ""
        width = 4 if expanded else 2
        lines = []
        if labels:
            header = "".join(f"{COL_LETTERS[c]:<{width}}" for c in range(COLS))
            lines.append(prefix + header.rstrip())
        for r in range(ROWS):
            cells = "".join(self._cell_text(self.grid[r][c], expanded) for c in range(COLS))
            label = f"{r:>2} " if labels else ""
            lines.append(label + cells.rstrip())
            if r == 4:
                lines.append(prefix + "~~~~~~ 楚 河 ~~~~~~ 汉 界 ~~~~~~")
        return "\n".join(lines)


class XiangqiGame(BaseBattle):
    """Chinese Chess battle (player1 = Red, moves first; player2 = Black)."""

    GAME_TYPE = "xiangqi"
    GAME_TITLE = "中国象棋"
    SIDE_LABELS = {1: "红方", 2: "黑方"}

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard(setup=True)
        self.last_move = None

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (0 <= from_row < ROWS and 0 <= from_col < COLS and 0 <= to_row < ROWS and 0 <= to_col < COLS):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not piece_move_allowed(grid, from_row, from_col, to_row, to_col):
            return False
        return not leaves_in_check(grid, from_row, from_col, to_row, to_col, is_red(piece))

    def apply_move(self, text):
        if self.finished:
            return False, "对局已结束"
        parsed = parse_xiangqi_move(text)
        if parsed is None:
            return False, "走法格式错误，请输入如 e6-e5 的格式（列 a-i，行 0-9）"
        fr, fc, tr, tc = parsed
        side = self.current
        red = side == 1
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False, "起点没有棋子"
        if is_red(piece) != red:
            return False, "这不是你的棋子"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "不符合该棋子的走法，或走后会导致己方被将军/王帅照面"
        captured = self.board.get_piece(tr, tc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.undo_info = (fr, fc, tr, tc, piece, captured)
        self.last_move = (fr, fc, tr, tc)
        token = format_xiangqi_move(fr, fc, tr, tc)
        mover = self.current_player()
        self._record_move(token)
        message = f"{mover.name} 走子 {token}"
        if captured is not None:
            message += f"，吃掉 {'红' if is_red(captured) else '黑'}{captured.upper()}"
        self._switch_turn()
        red_next = self.current == 1
        if not legal_moves(self.board.grid, red_next):
            if is_in_check(self.board.grid, red_next):
                message += "\n将死！对方无法解将，判负。"
                reason = "checkmate"
            else:
                message += "\n困毙（无合法走法），按规则判对方负。"
                reason = "stalemate"
            self.finish(side, reason)
        elif is_in_check(self.board.grid, red_next):
            message += "\n将军！"
        return True, message

    def _undo_last(self):
        fr, fc, tr, tc, piece, captured = self.undo_info
        self.board.place_piece(fr, fc, piece)
        self.board.place_piece(tr, tc, captured)
        self.last_move = None

    def _replay_token(self, token):
        parsed = parse_xiangqi_move(token)
        if parsed is None:
            return False
        fr, fc, tr, tc = parsed
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            return False
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.last_move = (fr, fc, tr, tc)
        self._switch_turn()
        return True

    def suggest_move(self, depth=SEARCH_DEPTH):
        """Minimax suggestion for the side to move (tips only, not an AI opponent)."""
        red = self.current == 1
        best_move = None
        best_score = None
        for move in legal_moves(self.board.grid, red):
            score = minimax(apply_to_copy(self.board.grid, move), depth - 1, not red)
            if best_score is None or (red and score > best_score) or ((not red) and score < best_score):
                best_move = move
                best_score = score
        return best_move, best_score

    def handle_extra_command(self, command):
        if command in ("tip", "t", "提示"):
            self._show_tip()
            return True
        return False

    def _show_tip(self):
        move, score = self.suggest_move()
        if move is None:
            print("当前没有合法走法。")
            return
        fr, fc, tr, tc = move
        print(f"提示（仅供参考，基于极小极大评估）：{format_xiangqi_move(fr, fc, tr, tc)}，"
              f"局面评分 {score}（正值有利于红方）")

    def render(self):
        style = self.config_manager.get_board_style()
        print(f"红方：{self.player1.name}    黑方：{self.player2.name}")
        print(self.board.render(style))
        if self.last_move is not None:
            print("上一步：" + format_xiangqi_move(*self.last_move))
