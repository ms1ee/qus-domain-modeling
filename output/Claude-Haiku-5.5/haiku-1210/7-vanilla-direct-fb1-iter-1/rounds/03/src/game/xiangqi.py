"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""
import re

from game.base import BaseGame
from ui.board_view import render_xiangqi

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
MATE_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
TOKEN_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")
ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
# (dr, dc, leg_dr, leg_dc): horse move and the blocking "leg" square
HORSE_JUMPS = (
    (-2, -1, -1, 0), (-2, 1, -1, 0), (2, -1, 1, 0), (2, 1, 1, 0),
    (-1, -2, 0, -1), (-1, 2, 0, -1), (1, -2, 0, -1), (1, 2, 0, -1),
)
# (dr, dc, eye_dr, eye_dc): elephant move and the blocking "eye" square
ELEPHANT_JUMPS = (
    (2, 2, 1, 1), (2, -2, 1, -1), (-2, 2, -1, 1), (-2, -2, -1, -1),
)


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def is_red(piece):
    return piece is not None and piece.isupper()


def in_palace(row, col, red):
    rows = range(7, 10) if red else range(0, 3)
    return row in rows and 3 <= col <= 5


def crossed_river(row, red):
    """Red crosses the river when row <= 4; Black when row >= 5."""
    return row <= 4 if red else row >= 5


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for r in range(low + 1, high):
        if grid[r][col] is not None:
            return False
    return True


def generate_pseudo_moves(grid, row, col):
    """Movement rules for one piece, ignoring whether the own king is left in check."""
    piece = grid[row][col]
    if piece is None:
        return []
    red = piece.isupper()
    kind = piece.upper()
    moves = []

    def can_go(tr, tc):
        if not in_bounds(tr, tc):
            return False
        target = grid[tr][tc]
        return target is None or is_red(target) != red

    if kind == "K":
        for dr, dc in ORTHOGONAL:
            tr, tc = row + dr, col + dc
            if in_palace(tr, tc, red) and can_go(tr, tc):
                moves.append((tr, tc))
    elif kind == "A":
        for dr, dc in DIAGONAL:
            tr, tc = row + dr, col + dc
            if in_palace(tr, tc, red) and can_go(tr, tc):
                moves.append((tr, tc))
    elif kind == "E":
        for dr, dc, er, ec in ELEPHANT_JUMPS:
            tr, tc = row + dr, col + dc
            if not in_bounds(tr, tc):
                continue
            if grid[row + er][col + ec] is not None:
                continue
            if red and tr <= 4:
                continue
            if not red and tr >= 5:
                continue
            if can_go(tr, tc):
                moves.append((tr, tc))
    elif kind == "H":
        for dr, dc, lr, lc in HORSE_JUMPS:
            tr, tc = row + dr, col + dc
            if not in_bounds(tr, tc):
                continue
            if grid[row + lr][col + lc] is not None:
                continue
            if can_go(tr, tc):
                moves.append((tr, tc))
    elif kind == "R":
        for dr, dc in ORTHOGONAL:
            tr, tc = row + dr, col + dc
            while in_bounds(tr, tc):
                target = grid[tr][tc]
                if target is None:
                    moves.append((tr, tc))
                else:
                    if is_red(target) != red:
                        moves.append((tr, tc))
                    break
                tr += dr
                tc += dc
    elif kind == "C":
        for dr, dc in ORTHOGONAL:
            tr, tc = row + dr, col + dc
            screen_found = False
            while in_bounds(tr, tc):
                target = grid[tr][tc]
                if not screen_found:
                    if target is None:
                        moves.append((tr, tc))
                    else:
                        screen_found = True
                else:
                    if target is not None:
                        if is_red(target) != red:
                            moves.append((tr, tc))
                        break
                tr += dr
                tc += dc
    elif kind == "P":
        forward = -1 if red else 1
        if can_go(row + forward, col):
            moves.append((row + forward, col))
        if crossed_river(row, red):
            for dc in (-1, 1):
                if can_go(row, col + dc):
                    moves.append((row, col + dc))
    return moves


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != by_red:
                continue
            if (row, col) in generate_pseudo_moves(grid, r, c):
                return True
    return False


def is_in_check(grid, red):
    """True when `red` side's king is attacked or the kings face each other.

    A side without a king on the board cannot be checked.
    """
    king = find_king(grid, red)
    if king is None:
        return False
    if kings_face(grid):
        return True
    return is_attacked(grid, king[0], king[1], not red)


def apply_move(grid, move):
    fr, fc, tr, tc = move
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def legal_moves(grid, red):
    result = []
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None or is_red(piece) != red:
                continue
            for tr, tc in generate_pseudo_moves(grid, r, c):
                move = (r, c, tr, tc)
                if not is_in_check(apply_move(grid, move), red):
                    result.append(move)
    return result


def evaluate_position(grid):
    """Material score from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = is_red(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(r, red):
                value += 10
            score += value if red else -value
    return score


def search_value(grid, red_turn, depth):
    """Minimax search. A side without legal moves loses (stalemate counts as loss)."""
    if depth == 0:
        return evaluate_position(grid)
    moves = legal_moves(grid, red_turn)
    if not moves:
        return -MATE_SCORE if red_turn else MATE_SCORE
    if red_turn:
        return max(search_value(apply_move(grid, mv), False, depth - 1) for mv in moves)
    return min(search_value(apply_move(grid, mv), True, depth - 1) for mv in moves)


class XiangqiBoard:
    ROWS = ROWS
    COLS = COLS

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial_layout()

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def setup_initial_layout(self):
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[0][col] = piece.lower()
            self.grid[9][col] = piece
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"


def format_token(fr, fc, tr, tc):
    return "%s%d%s%d" % (COLUMN_LETTERS[fc], fr, COLUMN_LETTERS[tc], tr)


def parse_token(text):
    """Parse 'b2e2' (column letter + row digit, twice) into (fr, fc, tr, tc)."""
    if not isinstance(text, str):
        return None
    cleaned = text.strip().lower().replace(" ", "").replace("-", "")
    match = TOKEN_PATTERN.match(cleaned)
    if not match:
        return None
    fc = COLUMN_LETTERS.index(match.group(1))
    fr = int(match.group(2))
    tc = COLUMN_LETTERS.index(match.group(3))
    tr = int(match.group(4))
    return fr, fc, tr, tc


class XiangqiGame(BaseGame):
    game_type = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()
        self.turn_red = True          # Red (player1) moves first
        self.move_list = []

    def _current_player(self):
        return self.player1 if self.turn_red else self.player2

    def move_tokens(self):
        return list(self.move_list)

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement rule check: piece must exist, move must follow its rules,
        and the mover's own king must not be left in check or facing the enemy king."""
        if self.finished:
            return False
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if (to_row, to_col) not in generate_pseudo_moves(grid, from_row, from_col):
            return False
        move = (from_row, from_col, to_row, to_col)
        return not is_in_check(apply_move(grid, move), is_red(piece))

    def make_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False, "对局已结束。"
        grid = self.board.grid
        piece = grid[from_row][from_col] if in_bounds(from_row, from_col) else None
        if piece is not None and is_red(piece) != self.turn_red:
            return False, "这不是你的棋子，请走己方棋子。"
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False, "走法不合法。"
        mover = self._current_player()
        captured = grid[to_row][to_col]
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        token = format_token(from_row, from_col, to_row, to_col)
        self.move_list.append(token)
        self.turn_red = not self.turn_red
        note = " 吃%s" % captured if captured else ""
        self._log_operation("第%d手 %s 走 %s%s" % (len(self.move_list), mover.name, token, note))
        self._record_action("move", token)
        message = "%s 走 %s%s" % (mover.name, token, note)
        if not legal_moves(self.board.grid, self.turn_red):
            if is_in_check(self.board.grid, self.turn_red):
                self.finish(mover, "将死")
                return True, message + "，将死对方，%s 获胜！" % mover.name
            self.finish(mover, "无子可动判负")
            return True, message + "，对方无子可动，%s 获胜！" % mover.name
        if is_in_check(self.board.grid, self.turn_red):
            message += "，将军！"
        return True, message

    def forfeit(self):
        current = self._current_player()
        winner = self.player2 if current is self.player1 else self.player1
        self.finish(winner, "认输")
        return True, "%s 认输，%s 获胜。" % (current.name, winner.name)

    def suggest_move(self, depth=2):
        """Minimax-based tip for the side to move. Returns (move, score) or None."""
        red = self.turn_red
        grid = self.board.grid
        moves = legal_moves(grid, red)
        if not moves:
            return None
        best_move = None
        best_score = None
        for move in moves:
            score = search_value(apply_move(grid, move), not red, depth - 1)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_score = score
                best_move = move
        return best_move, best_score

    def replay(self, entries):
        for action, payload in entries:
            if action != "move":
                continue
            parsed = parse_token(payload)
            if parsed is None:
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.grid[fr][fc]
            if piece is None:
                continue
            self.board.place_piece(tr, tc, piece)
            self.board.place_piece(fr, fc, None)
            self.move_list.append(format_token(fr, fc, tr, tc))
            self.turn_red = not self.turn_red

    # ----- interactive loop ---------------------------------------------
    def show_board(self):
        print(render_xiangqi(self.board.grid, self.config.get_board_style()))

    def run(self):
        if self.game_id is None:
            self.start_record()
        print("\n=== 中国象棋对局 ===")
        print("红方(先手，大写): %s    黑方(小写): %s" % (self.player1.name, self.player2.name))
        print("输入走法，格式为 起点列行号+终点列行号，如 b2e2（列 a-i，行 0-9）。")
        print("命令：tip 提示 / giveup 认输 / save 保存退出")
        try:
            while not self.finished:
                self.show_board()
                player = self._current_player()
                side = "红" if self.turn_red else "黑"
                raw = self.read_input("[%s方] %s 请走子: " % (side, player.name)).strip()
                command = raw.lower()
                if command in ("giveup", "认输"):
                    ok, message = self.forfeit()
                elif command in ("save", "quit", "退出"):
                    self.flush()
                    print("对局已保存（编号 %s），可通过'继续对局'恢复。" % self.game_id)
                    return
                elif command in ("tip", "提示"):
                    suggestion = self.suggest_move()
                    if suggestion is None:
                        print("当前没有可行走法。")
                    else:
                        move, score = suggestion
                        print("建议走法: %s（局面评分 %s，正数有利红方）"
                              % (format_token(*move), score))
                    continue
                else:
                    parsed = parse_token(raw)
                    if parsed is None:
                        print("走法格式错误，请输入如 b2e2 的走法。")
                        continue
                    ok, message = self.make_move(*parsed)
                    if not ok:
                        print(message)
                        continue
                print(message)
            self.show_board()
        finally:
            self.flush()
