"""Chinese Chess (Xiangqi) battle module."""
import re
import time

ROWS = 10
COLS = 9
RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
ENDGAME_PIECE_LIMIT = 10
CACHE_INTERVAL = 5
SPACING = {"compact": 1, "standard": 2, "expanded": 3}

ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAGONAL = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ELEPHANT_JUMPS = ((2, 2), (2, -2), (-2, 2), (-2, -2))
HORSE_JUMPS = ((2, 1), (2, -1), (-2, 1), (-2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2))
SOLDIER_STEPS = ((-1, 0), (1, 0), (0, 1), (0, -1))


# ----- rule helpers (operate on a grid of 10 rows x 9 columns) ----------
def is_red(piece):
    return piece is not None and piece.isupper()


def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    if not 3 <= col <= 5:
        return False
    return 7 <= row <= 9 if red else 0 <= row <= 2


def crossed_river(row, red):
    """True if a piece of the given side located at `row` is on the opponent's half."""
    return row <= 4 if red else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        for col in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][col] is not None:
                count += 1
    else:
        for row in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[row][fc] is not None:
                count += 1
    return count


def is_pseudo_legal(grid, fr, fc, tr, tc):
    """Movement rule check ignoring whether the own king is left in check."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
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
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, red)
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, red)
    if kind == "E":
        if adr != 2 or adc != 2 or crossed_river(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (adr, adc) not in ((2, 1), (1, 2)):
            return False
        if adr == 2:
            leg_row, leg_col = fr + dr // 2, fc
        else:
            leg_row, leg_col = fr, fc + dc // 2
        return grid[leg_row][leg_col] is None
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
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and crossed_river(fr, red):
            return True
        return False
    return False


def candidate_targets(grid, fr, fc):
    """Yield squares that a piece might reach (filtered later by is_pseudo_legal)."""
    kind = grid[fr][fc].upper()
    if kind in ("R", "C"):
        for dr, dc in ORTHOGONAL:
            row, col = fr + dr, fc + dc
            while in_bounds(row, col):
                yield row, col
                row += dr
                col += dc
        return
    if kind == "K":
        steps = ORTHOGONAL
    elif kind == "A":
        steps = DIAGONAL
    elif kind == "E":
        steps = ELEPHANT_JUMPS
    elif kind == "H":
        steps = HORSE_JUMPS
    elif kind == "P":
        steps = SOLDIER_STEPS
    else:
        return
    for dr, dc in steps:
        row, col = fr + dr, fc + dc
        if in_bounds(row, col):
            yield row, col


def find_king(grid, red):
    target = "K" if red else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return row, col
    return None


def _kings_face_each_other(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    for row in range(low + 1, high):
        if grid[row][col] is not None:
            return False
    return True


def is_in_check(grid, red):
    """True if the king of `red` side is attacked or the kings face each other."""
    king = find_king(grid, red)
    if king is None:
        return True
    if _kings_face_each_other(grid):
        return True
    king_row, king_col = king
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is not None and is_red(piece) != red:
                if is_pseudo_legal(grid, row, col, king_row, king_col):
                    return True
    return False


def apply_move(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def is_legal_move(grid, fr, fc, tr, tc):
    if not is_pseudo_legal(grid, fr, fc, tr, tc):
        return False
    red = is_red(grid[fr][fc])
    return not is_in_check(apply_move(grid, fr, fc, tr, tc), red)


def generate_pseudo_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or is_red(piece) != red:
                continue
            for tr, tc in candidate_targets(grid, fr, fc):
                if is_pseudo_legal(grid, fr, fc, tr, tc):
                    moves.append((fr, fc, tr, tc))
    return moves


def generate_legal_moves(grid, red):
    return [move for move in generate_pseudo_moves(grid, red)
            if not is_in_check(apply_move(grid, *move), red)]


def evaluate(grid):
    """Material evaluation from Red's perspective."""
    score = 0
    for row in grid:
        for piece in row:
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            score += value if is_red(piece) else -value
    return score


def minimax(grid, red_turn, depth):
    """Minimax search returning the score from Red's perspective."""
    if depth == 0:
        return evaluate(grid)
    moves = generate_pseudo_moves(grid, red_turn)
    if not moves:
        return -MATE_SCORE if red_turn else MATE_SCORE
    best = None
    for move in moves:
        score = minimax(apply_move(grid, *move), not red_turn, depth - 1)
        if best is None or (red_turn and score > best) or (not red_turn and score < best):
            best = score
    return best


def best_move(grid, red, depth=2):
    """Return ((fr, fc, tr, tc), score) for the best legal move, or (None, None)."""
    moves = generate_legal_moves(grid, red)
    best, best_score = None, None
    for move in moves:
        score = minimax(apply_move(grid, *move), not red, depth - 1)
        if best_score is None or (red and score > best_score) or (not red and score < best_score):
            best, best_score = move, score
    return best, best_score


def format_move(fr, fc, tr, tc):
    return "%s%d%s%d" % (chr(97 + fc), fr, chr(97 + tc), tr)


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black's back rank, row 9 = Red's back rank."""

    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        back_rank = ["R", "H", "E", "A", "K", "A", "E", "H", "R"]
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        self.grid[7][1] = self.grid[7][7] = "C"
        self.grid[2][1] = self.grid[2][7] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def count_pieces(self, exclude_kings=True):
        count = 0
        for row in self.grid:
            for piece in row:
                if piece is not None and not (exclude_kings and piece.upper() == "K"):
                    count += 1
        return count


class XiangqiGame:
    """Two-player Xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.game_type = "xiangqi"
        self.board = XiangqiBoard()
        self.red_to_move = True
        self.moves = []
        self.game_id = None
        self.start_time = None
        self.winner = None
        self.finished = False

    # ----- helpers -------------------------------------------------------
    def player_for_side(self, red):
        return self.player1 if red else self.player2

    @staticmethod
    def format_sequence(moves):
        return " ".join("%d,%d,%d,%d" % move for move in moves)

    @staticmethod
    def parse_sequence(text):
        return [tuple(int(x) for x in match)
                for match in re.findall(r"(\d+),(\d+),(\d+),(\d+)", text or "")]

    @staticmethod
    def parse_move(text):
        """Parse a move like 'h2e2' (column a-i, row 0-9). Returns (fr, fc, tr, tc) or None."""
        normalized = re.sub(r"\s+", "", text or "").lower()
        match = re.fullmatch(r"([a-i])(\d)([a-i])(\d)", normalized)
        if not match:
            return None
        fc = ord(match.group(1)) - 97
        fr = int(match.group(2))
        tc = ord(match.group(3)) - 97
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _apply(self, fr, fc, tr, tc):
        piece = self.board.get_piece(fr, fc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.moves.append((fr, fc, tr, tc))
        self.red_to_move = not self.red_to_move
        if len(self.moves) % CACHE_INTERVAL == 0:
            self._save_progress()

    def _save_progress(self):
        if self.game_id is not None:
            self.db_manager.update_game_moves(
                self.game_id, self.format_sequence(self.moves), len(self.moves))

    def _finish(self, red_winner, reason):
        self.finished = True
        self.winner = self.player_for_side(red_winner) if red_winner is not None else None
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner else None
            self.db_manager.finish_game(
                self.game_id, winner_id, int(time.time()), len(self.moves),
                self.format_sequence(self.moves), end_reason=reason)
            self.db_manager.add_operation_log(self.game_id, "finish", reason)

    def _suspend(self, reason):
        if self.finished:
            return
        self._save_progress()
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, "suspend", reason)
        print("对局已保存，可在『继续对局』中恢复。")

    def _prepare(self, game_id, resume_moves):
        if game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                self.game_type, self.player1.player_id, self.player2.player_id, self.start_time)
            self.db_manager.add_operation_log(self.game_id, "start", "xiangqi battle started")
        else:
            self.game_id = game_id
            if self.start_time is None:
                self.start_time = int(time.time())
            self.db_manager.add_operation_log(
                game_id, "resume", "%d moves restored" % len(resume_moves or []))
        for fr, fc, tr, tc in (resume_moves or []):
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                continue
            self.board.place_piece(tr, tc, piece)
            self.board.place_piece(fr, fc, None)
            self.moves.append((fr, fc, tr, tc))
            self.red_to_move = not self.red_to_move

    def _show_tip(self):
        if self.board.count_pieces() > ENDGAME_PIECE_LIMIT:
            print("提示功能仅在残局阶段开放（非帅将棋子不超过 %d 枚）。" % ENDGAME_PIECE_LIMIT)
            return
        move, score = best_move(self.board.grid, self.red_to_move, depth=2)
        if move is None:
            print("当前没有合法走法。")
            return
        print("提示：建议走 %s（局面评估 %d，极小化极大搜索深度 2）" % (
            format_move(*move), score))

    # ----- presentation --------------------------------------------------
    def render(self, style="standard"):
        spacing = SPACING.get(style, 2)
        lines = ["   " + "".join(chr(97 + c).ljust(spacing) for c in range(COLS)).rstrip()]
        for row in range(ROWS):
            cells = []
            for col in range(COLS):
                piece = self.board.get_piece(row, col)
                if piece is None:
                    symbol = "+"
                elif is_red(piece):
                    symbol = RED_NAMES[piece.upper()]
                else:
                    symbol = BLACK_NAMES[piece.upper()]
                cells.append(symbol.ljust(spacing))
            lines.append(("%2d " % row + "".join(cells)).rstrip())
            if row == 4:
                lines.append("   " + "楚河".ljust(max(4, COLS * spacing - 4)) + "汉界")
            if style == "expanded" and row < ROWS - 1 and row != 4:
                lines.append("")
        print("\n".join(lines))

    # ----- main loop -----------------------------------------------------
    def run(self, game_id=None, resume_moves=None):
        self._prepare(game_id, resume_moves)
        style = self.config_manager.get_board_style()
        print("\n===== 中国象棋 =====")
        print("红方(先手): %s    黑方: %s" % (self.player1.name, self.player2.name))
        print("输入走法如 h2e2（列 a-i，行 0-9），命令: tip/提示  giveup/认输  exit/退出")
        try:
            while not self.finished:
                self.render(style)
                mover_red = self.red_to_move
                side = "红方" if mover_red else "黑方"
                player = self.player_for_side(mover_red)
                text = input("[%s %s] 请输入走法 > " % (player.name, side)).strip()
                command = text.lower()
                if command in ("exit", "quit", "退出"):
                    self._suspend("exit")
                    break
                if command in ("giveup", "forfeit", "认输"):
                    self._finish(not mover_red, "forfeit")
                    print("%s 认输。" % player.name)
                    break
                if command in ("tip", "提示"):
                    self._show_tip()
                    continue
                parsed = self.parse_move(text)
                if parsed is None:
                    print("走法格式错误，请输入如 h2e2 的走法（列 a-i，行 0-9）。")
                    continue
                fr, fc, tr, tc = parsed
                piece = self.board.get_piece(fr, fc)
                if piece is None:
                    print("起点没有棋子。")
                    continue
                if is_red(piece) != mover_red:
                    print("这不是你的棋子。")
                    continue
                if not self._is_valid_move(fr, fc, tr, tc):
                    print("该走法不符合规则（或会导致己方被将军）。")
                    continue
                self._apply(fr, fc, tr, tc)
                opponent_red = not mover_red
                if not generate_legal_moves(self.board.grid, opponent_red):
                    self.render(style)
                    print("%s 无子可动，%s 获胜！" % (
                        self.player_for_side(opponent_red).name, player.name))
                    self._finish(mover_red, "checkmate or no legal move")
                    break
                if is_in_check(self.board.grid, opponent_red):
                    print("将军！")
        except (EOFError, KeyboardInterrupt):
            print()
            self._suspend("interrupted")
        return self.winner
