"""Chinese Chess (Xiangqi) battle module."""

import re
import time

RED = "red"
BLACK = "black"
ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SEPARATORS = {"compact": 1, "standard": 2, "expanded": 3}
MATE_SCORE = 100000
TIP_PIECE_LIMIT = 12          # tips are offered in the endgame phase (<= 12 pieces)
TIP_DEPTH = 2
CACHE_INTERVAL = 5
_MOVE_PATTERN = re.compile(r"^([a-i])([0-9])([a-i])([0-9])$")

INITIAL_LAYOUT = [
    ["r", "h", "e", "a", "k", "a", "e", "h", "r"],
    [None] * 9,
    [None, "c", None, None, None, None, None, "c", None],
    ["p", None, "p", None, "p", None, "p", None, "p"],
    [None] * 9,
    [None] * 9,
    ["P", None, "P", None, "P", None, "P", None, "P"],
    [None, "C", None, None, None, None, None, "C", None],
    [None] * 9,
    ["R", "H", "E", "A", "K", "A", "E", "H", "R"],
]


# ---------------- module-level rule helpers ----------------
def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def _in_palace(row, col, red):
    rows = (7, 8, 9) if red else (0, 1, 2)
    return row in rows and 3 <= col <= 5


def _count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same rank or file."""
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


def _pseudo_legal(grid, fr, fc, tr, tc):
    """Movement-rule check for a piece, ignoring whether own king is left in check."""
    if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    target = grid[tr][tc]
    red = piece.isupper()
    if target is not None and target.isupper() == red:
        return False

    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":
        return _in_palace(tr, tc, red) and adr + adc == 1
    if kind == "A":
        return _in_palace(tr, tc, red) and adr == 1 and adc == 1
    if kind == "E":
        if (red and tr < 5) or ((not red) and tr > 4):
            return False  # elephants may not cross the river
        if adr != 2 or adc != 2:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None  # elephant's eye
    if kind == "H":
        if (adr, adc) == (2, 1):
            return grid[fr + dr // 2][fc] is None         # horse's leg
        if (adr, adc) == (1, 2):
            return grid[fr][fc + dc // 2] is None
        return False
    if kind in ("R", "C"):
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1  # cannon captures by jumping exactly one piece
    if kind == "P":
        forward = -1 if red else 1
        if dc == 0 and dr == forward:
            return True
        crossed = (fr <= 4) if red else (fr >= 5)
        return crossed and dr == 0 and adc == 1
    return False


def _find_king(grid, red):
    target = "K" if red else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == target:
                return r, c
    return None


def _kings_face(grid):
    red_king = _find_king(grid, True)
    black_king = _find_king(grid, False)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return _count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def _attacked(grid, row, col, by_red):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece.isupper() == by_red:
                if _pseudo_legal(grid, r, c, row, col):
                    return True
    return False


def _in_check(grid, red):
    king = _find_king(grid, red)
    if king is None:
        return False
    return _attacked(grid, king[0], king[1], not red)


def _move_on_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def _legal_moves(grid, red):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece.isupper() != red:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if not _pseudo_legal(grid, fr, fc, tr, tc):
                        continue
                    new = _move_on_copy(grid, fr, fc, tr, tc)
                    if not _in_check(new, red) and not _kings_face(new):
                        moves.append((fr, fc, tr, tc))
    return moves


def _evaluate(grid, red_view):
    score = 0
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is None:
                continue
            value = PIECE_VALUES[piece.upper()]
            if piece == "P" and r <= 4:
                value += 10
            elif piece == "p" and r >= 5:
                value += 10
            score += value if piece.isupper() == red_view else -value
    return score


def _search(grid, red, depth, root_red):
    """Minimax search. Scores are from the root side's perspective."""
    moves = _legal_moves(grid, red)
    if not moves:
        return -MATE_SCORE if red == root_red else MATE_SCORE
    if depth <= 0:
        return _evaluate(grid, root_red)
    maximize = red == root_red
    best = None
    for fr, fc, tr, tc in moves:
        score = _search(_move_on_copy(grid, fr, fc, tr, tc), not red, depth - 1, root_red)
        if best is None or (maximize and score > best) or (not maximize and score < best):
            best = score
    return best


class XiangqiBoard:
    def __init__(self, initial=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if initial:
            self.setup_initial()

    def setup_initial(self):
        self.grid = [row[:] for row in INITIAL_LAYOUT]

    def get_piece(self, row, col):
        return self.grid[row][col]

    def place_piece(self, row, col, piece):
        if not _in_bounds(row, col):
            raise ValueError(f"position out of board: ({row}, {col})")
        if piece is not None and piece not in PIECE_NAMES:
            raise ValueError(f"unknown piece code: {piece}")
        self.grid[row][col] = piece

    def piece_count(self):
        return sum(1 for row in self.grid for p in row if p is not None)

    def render(self, style="standard"):
        sep = SEPARATORS.get(style, 2)
        gap = "-" * sep
        cell_width = 2 + sep
        lines = ["   " + "".join(c.ljust(cell_width) for c in COL_LETTERS).rstrip()]
        for r in range(ROWS):
            cells = [PIECE_NAMES[p] if p is not None else "+ " for p in self.grid[r]]
            lines.append(f"{r:>2} " + gap.join(cells))
            if r == 4:
                lines.append("   " + "楚 河".ljust(COLS * cell_width // 2) + "汉 界")
        return "\n".join(lines)


class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1          # plays Red (moves first)
        self.player2 = player2          # plays Black
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.game_id = None
        self.start_time = None
        self.moves = []
        self.current_color = RED
        self.operation_log = []
        self.winner = None
        self.finished = False

    # ---------------- helpers ----------------
    def _player_for_color(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _opposite(color):
        return BLACK if color == RED else RED

    @staticmethod
    def _side_text(color):
        return "红方(帅)" if color == RED else "黑方(将)"

    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.match(text.strip().lower())
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1))
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Legal move check for the piece at the source square (does not check turn order)."""
        grid = self.board.grid
        if not (_in_bounds(from_row, from_col) and _in_bounds(to_row, to_col)):
            return False
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not _pseudo_legal(grid, from_row, from_col, to_row, to_col):
            return False
        new_grid = _move_on_copy(grid, from_row, from_col, to_row, to_col)
        red = piece.isupper()
        return not _in_check(new_grid, red) and not _kings_face(new_grid)

    def restore_moves(self, moves):
        """Replay saved moves when continuing an unfinished battle."""
        for text in moves:
            parsed = self._parse_move(text)
            if parsed is None or not self._is_valid_move(*parsed):
                return False
            self._apply_move(*parsed)
            self.current_color = self._opposite(self.current_color)
        return True

    def _apply_move(self, fr, fc, tr, tc):
        piece = self.board.get_piece(fr, fc)
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.moves.append(self._format_move(fr, fc, tr, tc))

    def suggest_move(self, depth=TIP_DEPTH):
        """Use minimax to suggest the best move. Returns (move_text, score) or None."""
        red = self.current_color == RED
        best = None
        for mv in _legal_moves(self.board.grid, red):
            new_grid = _move_on_copy(self.board.grid, *mv)
            score = _search(new_grid, not red, depth - 1, red)
            if best is None or score > best[1]:
                best = (mv, score)
        if best is None:
            return None
        return self._format_move(*best[0]), best[1]

    def _log(self, action, detail=""):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action} {detail}".rstrip())
        if self.game_id is not None:
            self.db.add_log(self.game_id, action, detail)

    def _save_progress(self):
        if self.game_id is not None and not self.finished:
            self.db.save_moves(self.game_id, self.moves)

    def _finish_game(self, winner):
        self.finished = True
        self.winner = winner
        if self.game_id is not None:
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )
        self._log("finish", winner.name if winner is not None else "draw")

    # ---------------- interactive loop ----------------
    def run(self):
        """Run the interactive battle. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("start", f"红方:{self.player1.name} 黑方:{self.player2.name}")
        style = self.config.get_display_style()
        print("\n中国象棋对局开始（红方先行）。")
        self._print_help()
        while not self.finished:
            print(self.board.render(style))
            player = self._player_for_color(self.current_color)
            print(f"当前回合: {self._side_text(self.current_color)} {player.name}")
            if _in_check(self.board.grid, self.current_color == RED):
                print("【提示】当前处于被将军状态！")
            try:
                raw = input("请输入走法(如 b2e2)，h提示 / q认输 / s保存退出: ")
            except EOFError:
                raw = "s"
            cmd = raw.strip().lower()

            if cmd == "s":
                self._save_progress()
                self._log("suspend", "")
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return "suspended"
            if cmd == "q":
                opponent = self._player_for_color(self._opposite(self.current_color))
                self._finish_game(opponent)
                print(f"{player.name} 认输，{opponent.name} 获胜！")
                break
            if cmd == "h":
                self._show_tip()
                continue
            if cmd == "help":
                self._print_help()
                continue

            parsed = self._parse_move(raw)
            if parsed is None:
                print("走法格式错误，请使用如 b2e2 的格式（列 a-i，行 0-9，先起点后终点）。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc) if _in_bounds(fr, fc) else None
            if piece is None:
                print("起点没有棋子。")
                continue
            color = RED if piece.isupper() else BLACK
            if color != self.current_color:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("非法走法，请检查棋子规则、是否被将军或是否造成王见面。")
                continue

            captured = self.board.get_piece(tr, tc)
            self._apply_move(fr, fc, tr, tc)
            self._log("move", self.moves[-1])
            if captured is not None and captured.upper() == "K":
                self._finish_game(player)
                print("吃掉对方将帅，本局结束！")
                break

            next_color = self._opposite(color)
            self.current_color = next_color
            if len(self.moves) % CACHE_INTERVAL == 0:
                self._save_progress()

            if not _legal_moves(self.board.grid, next_color == RED):
                in_check = _in_check(self.board.grid, next_color == RED)
                self._finish_game(player)
                if in_check:
                    print(f"将死！{player.name} 获胜。")
                else:
                    print(f"困毙（和棋无效）！{player.name} 获胜。")
                break
            if _in_check(self.board.grid, next_color == RED):
                print("将军！")

        if self.finished:
            self._save_progress()
        return "finished" if self.finished else "suspended"

    def _show_tip(self):
        if self.board.piece_count() > TIP_PIECE_LIMIT:
            print(f"走法提示仅在残局阶段（场上不超过 {TIP_PIECE_LIMIT} 枚棋子）提供。")
            return
        result = self.suggest_move()
        if result is None:
            print("当前没有可用走法。")
            return
        move_text, score = result
        print(f"提示（极小化极大搜索，深度 {TIP_DEPTH}）: 建议走 {move_text}，评估分 {score}")

    def _print_help(self):
        print("命令: 走法(如 b2e2) | h 提示(残局) | q 认输 | s 保存退出")
