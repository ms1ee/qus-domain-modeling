"""Chinese Chess (Xiangqi) battle module.

Board: 10 rows x 9 columns, grid[row][col], row 0 = Black's back rank, row 9 = Red's.
Piece codes: uppercase = Red, lowercase = Black; K/A/E/H/R/C/P.
Minimax (depth-limited, alpha-beta) is used exclusively for move tips, never to play.
"""
import copy
import re

from game.base import BattleSession

ROWS = 10
COLS = 9
COLUMN_LETTERS = "abcdefghi"
RED_PALACE_ROWS = (7, 8, 9)
BLACK_PALACE_ROWS = (0, 1, 2)
PALACE_COLS = (3, 4, 5)
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
SOLDIER_RIVER_BONUS = 30
MATE_SCORE = 100000
SEARCH_DEPTH = 2
SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])(\d)\s*[-\s>,]*\s*([a-iA-I])(\d)\s*")


def parse_move_text(text):
    """Parses 'b2 b4' / 'b2b4' / 'b2>b4' into (from_row, from_col, to_row, to_col)."""
    match = MOVE_PATTERN.fullmatch(text or "")
    if not match:
        return None
    fc = ord(match.group(1).lower()) - ord("a")
    fr = int(match.group(2))
    tc = ord(match.group(3).lower()) - ord("a")
    tr = int(match.group(4))
    return fr, fc, tr, tc


def cell_name(row, col):
    return f"{COLUMN_LETTERS[col]}{row}"


def is_red(piece):
    return piece is not None and piece.isupper()


def same_side(a, b):
    return a is not None and b is not None and a.isupper() == b.isupper()


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, red):
    rows = RED_PALACE_ROWS if red else BLACK_PALACE_ROWS
    return row in rows and col in PALACE_COLS


def crosses_river(row, red):
    """True if a piece of the given colour at this row has crossed the river."""
    return row <= 4 if red else row >= 5


def _count_between(grid, fr, fc, tr, tc):
    count = 0
    if fr == tr:
        step = 1 if tc > fc else -1
        for c in range(fc + step, tc, step):
            if grid[fr][c] is not None:
                count += 1
    else:
        step = 1 if tr > fr else -1
        for r in range(fr + step, tr, step):
            if grid[r][fc] is not None:
                count += 1
    return count


def can_piece_move(grid, fr, fc, tr, tc):
    """Movement-rule engine for all 7 piece types (both colours)."""
    if not (in_board(fr, fc) and in_board(tr, tc)) or (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    if same_side(piece, target):
        return False
    red = piece.isupper()
    dr = tr - fr
    dc = tc - fc
    ar, ac = abs(dr), abs(dc)
    kind = piece.upper()
    if kind == "K":
        return in_palace(tr, tc, red) and ar + ac == 1
    if kind == "A":
        return in_palace(tr, tc, red) and ar == 1 and ac == 1
    if kind == "E":
        if ar != 2 or ac != 2 or crosses_river(tr, red):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if (ar, ac) == (2, 1):
            leg_r, leg_c = fr + dr // 2, fc
        elif (ar, ac) == (1, 2):
            leg_r, leg_c = fr, fc + dc // 2
        else:
            return False
        return grid[leg_r][leg_c] is None
    if kind == "R":
        if dr != 0 and dc != 0:
            return False
        return _count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if dr != 0 and dc != 0:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "P":
        if ar + ac != 1:
            return False
        forward = -1 if red else 1
        if dr == forward and dc == 0:
            return True
        return dr == 0 and crosses_river(fr, red)
    return False


def find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def kings_face_each_other(grid):
    red_king = find_king(grid, True)
    black_king = find_king(grid, False)
    if red_king is None or black_king is None or red_king[1] != black_king[1]:
        return False
    col = red_king[1]
    low, high = sorted((red_king[0], black_king[0]))
    return all(grid[r][col] is None for r in range(low + 1, high))


def is_attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red and \
                    can_piece_move(grid, r, c, row, col):
                return True
    return False


def in_check(grid, red):
    king = find_king(grid, red)
    if king is None:
        return False
    if kings_face_each_other(grid):
        return True
    return is_attacked(grid, king[0], king[1], not red)


def is_legal_move(grid, fr, fc, tr, tc):
    """Pattern-legal and does not leave the mover's own general in check."""
    if not can_piece_move(grid, fr, fc, tr, tc):
        return False
    piece = grid[fr][fc]
    red = piece.isupper()
    captured = grid[tr][tc]
    grid[tr][tc] = piece
    grid[fr][fc] = None
    try:
        illegal = in_check(grid, red)
    finally:
        grid[fr][fc] = piece
        grid[tr][tc] = captured
    return not illegal


def generate_legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_legal_move(grid, fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            red = piece.isupper()
            value = PIECE_VALUES[piece.upper()]
            if piece.upper() == "P" and crosses_river(r, red):
                value += SOLDIER_RIVER_BONUS
            score += value if red else -value
    return score


def _apply_raw(grid, move):
    fr, fc, tr, tc = move
    captured = grid[tr][tc]
    grid[tr][tc] = grid[fr][fc]
    grid[fr][fc] = None
    return captured


def _undo_raw(grid, move, captured):
    fr, fc, tr, tc = move
    grid[fr][fc] = grid[tr][tc]
    grid[tr][tc] = captured


def _search(grid, red_to_move, depth, alpha, beta):
    moves = generate_legal_moves(grid, red_to_move)
    if not moves:
        return -MATE_SCORE - depth if red_to_move else MATE_SCORE + depth
    if depth == 0:
        return evaluate(grid)
    if red_to_move:
        best = float("-inf")
        for move in moves:
            captured = _apply_raw(grid, move)
            score = _search(grid, False, depth - 1, alpha, beta)
            _undo_raw(grid, move, captured)
            best = max(best, score)
            alpha = max(alpha, best)
            if alpha >= beta:
                break
        return best
    best = float("inf")
    for move in moves:
        captured = _apply_raw(grid, move)
        score = _search(grid, True, depth - 1, alpha, beta)
        _undo_raw(grid, move, captured)
        best = min(best, score)
        beta = min(beta, best)
        if alpha >= beta:
            break
    return best


def best_move(grid, red, depth=SEARCH_DEPTH):
    """Minimax with alpha-beta pruning. Returns ((fr, fc, tr, tc) or None, score)."""
    work = copy.deepcopy(grid)
    moves = generate_legal_moves(work, red)
    if not moves:
        return None, (-MATE_SCORE if red else MATE_SCORE)
    chosen = None
    best_score = float("-inf") if red else float("inf")
    alpha, beta = float("-inf"), float("inf")
    for move in moves:
        captured = _apply_raw(work, move)
        score = _search(work, not red, depth - 1, alpha, beta)
        _undo_raw(work, move, captured)
        if red:
            if score > best_score:
                best_score, chosen = score, move
            alpha = max(alpha, score)
        else:
            if score < best_score:
                best_score, chosen = score, move
            beta = min(beta, score)
    return chosen, best_score


class XiangqiBoard:
    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back_rank = "RHEAKAEHR"
        for col, piece in enumerate(back_rank):
            self.grid[9][col] = piece
            self.grid[0][col] = piece.lower()
        for col in (1, 7):
            self.grid[7][col] = "C"
            self.grid[2][col] = "c"
        for col in (0, 2, 4, 6, 8):
            self.grid[6][col] = "P"
            self.grid[3][col] = "p"

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not in_board(row, col):
            raise ValueError("坐标超出棋盘范围")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"无效的棋子代码: {piece!r}")
        self.grid[row][col] = piece

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COLUMN_LETTERS)]
        for r in range(ROWS):
            if r == 5:
                lines.append("   ~~~~~ 楚 河 ~~~~~ 汉 界 ~~~~~")
            cells = [PIECE_NAMES.get(self.grid[r][c], "+") for c in range(COLS)]
            lines.append(f"{r:>2} " + sep.join(cells))
        return "\n".join(lines)


class XiangqiGame(BattleSession):
    game_type = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        super().__init__(player1, player2, db_manager, config_manager)
        self.board = XiangqiBoard()

    # ----- rules -----
    def _red_to_move(self):
        return len(self.history) % 2 == 0

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        return is_legal_move(self.board.grid, from_row, from_col, to_row, to_col)

    def _own_piece(self, row, col):
        piece = self.board.grid[row][col]
        return piece is not None and piece.isupper() == self._red_to_move()

    # ----- hooks -----
    def _build_entry(self, fr, fc, tr, tc):
        grid = self.board.grid
        return {
            "player_id": self.current_player.player_id,
            "player_name": self.current_player.name,
            "coord": f"{cell_name(fr, fc)}>{cell_name(tr, tc)}",
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": grid[fr][fc],
            "captured": grid[tr][tc],
        }

    def _entry_from_coordinate(self, coordinate):
        parsed = parse_move_text(coordinate)
        if parsed is None or not self._is_valid_move(*parsed):
            return None
        return self._build_entry(*parsed)

    def _apply_entry(self, entry):
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        grid = self.board.grid
        grid[tr][tc] = entry["piece"]
        grid[fr][fc] = None

    def _revert_entry(self, entry):
        fr, fc = entry["from"]
        tr, tc = entry["to"]
        grid = self.board.grid
        grid[fr][fc] = entry["piece"]
        grid[tr][tc] = entry["captured"]

    # ----- actions -----
    def _check_game_end(self):
        """After a move: if the side to move has no legal moves it loses."""
        grid = self.board.grid
        to_move_red = self._red_to_move()
        if generate_legal_moves(grid, to_move_red):
            return None
        reason = "将死" if in_check(grid, to_move_red) else "无子可动"
        winner = self._opponent(self.current_player)
        self._finish(winner)
        return f"{reason}，{winner.name} 获胜"

    def get_tip(self, depth=SEARCH_DEPTH):
        move, score = best_move(self.board.grid, self._red_to_move(), depth)
        if move is None:
            return None, score
        return move, score

    # ----- interaction -----
    def play(self):
        if self.finished:
            return self.winner
        if self.game_id is None:
            self._begin_record()
        try:
            self._loop()
        except (KeyboardInterrupt, EOFError):
            self._suspend()
            print("\n对局已自动暂存，可在【继续对局】中恢复。")
        except Exception:
            self._suspend()
            raise
        return self.winner

    def _loop(self):
        while not self.finished:
            print(self.board.render(self.config.get_display_style()))
            side = "红方" if self._red_to_move() else "黑方"
            print(f"当前回合：{self.current_player.name}（{side}）")
            text = input("请输入走法（如 b2 b4），或输入 提示/tip、悔棋/undo、认输/forfeit、"
                         "暂存退出/quit: ").strip()
            command = text.lower()
            if command in ("tip", "提示"):
                move, score = self.get_tip()
                if move is None:
                    print("当前没有可行走法。")
                else:
                    fr, fc, tr, tc = move
                    print(f"提示走法：{cell_name(fr, fc)}>{cell_name(tr, tc)}（评估分 {score}）")
                continue
            if command in ("undo", "悔棋"):
                _, message = self.undo()
                print(message)
                continue
            if command in ("forfeit", "认输"):
                self.forfeit()
                continue
            if command in ("quit", "exit", "退出", "暂存退出"):
                self._suspend()
                print("对局已暂存，可在【继续对局】中恢复。")
                return
            parsed = parse_move_text(text)
            if parsed is None:
                print("走法格式错误，请输入如 b2 b4 的格式（列字母 + 行号）。")
                continue
            fr, fc, tr, tc = parsed
            if not (in_board(fr, fc) and in_board(tr, tc)):
                print("坐标超出棋盘范围。")
                continue
            if self.board.grid[fr][fc] is None:
                print("起点没有棋子。")
                continue
            if not self._own_piece(fr, fc):
                print("这不是你的棋子，请重新输入。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("该走法不符合象棋规则，或会导致己方被将军。")
                continue
            self._commit_move(self._build_entry(fr, fc, tr, tc))
            end_message = self._check_game_end()
            if end_message:
                print(end_message)
            elif in_check(self.board.grid, self._red_to_move()):
                print("将军！")
        print(self.board.render(self.config.get_display_style()))
        print(f"对局结束：{self.result_text()}")
