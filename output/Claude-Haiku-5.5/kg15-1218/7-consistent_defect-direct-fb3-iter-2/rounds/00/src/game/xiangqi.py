"""Chinese chess (xiangqi) battle module: rule engine, special rules and minimax tips."""

import re

ROWS = 10
COLS = 9
RED_SIDE = "red"
BLACK_SIDE = "black"
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "   "}
MOVE_PATTERN = re.compile(r"([a-iA-I])(\d)\s*[-,]?\s*([a-iA-I])(\d)")
TIP_MIN_MOVES = 10
WIN_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
HELP_TEXT = """命令说明：
  走子：如 b7e7（列 a-i，行 0-9，行 0 在顶部为黑方底线）
  tip    ：提示（对局至少进行10步后可用）
  forfeit：当前走子方认输
  save   ：暂存对局并返回大厅
  help   ：显示帮助
棋子代码：大写为红方，小写为黑方；K帅/k将 A仕/a士 E相/e象 H马/h R车/r C炮/c P兵/p卒"""


def _opposite(side):
    return BLACK_SIDE if side == RED_SIDE else RED_SIDE


def _coord_text(row, col):
    return f"{chr(ord('a') + col)}{row}"


def _side_of(piece):
    return RED_SIDE if piece.isupper() else BLACK_SIDE


class XiangqiBoard:
    """10x9 board. grid[row][col] is a piece code or None.
    Row 0 is Black's back rank, row 9 is Red's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        back = "rheakaehr"
        for col, piece in enumerate(back):
            self.grid[0][col] = piece
            self.grid[9][col] = piece.upper()
        self.grid[2][1] = self.grid[2][7] = "c"
        self.grid[7][1] = self.grid[7][7] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def piece_at(self, row, col):
        return self.grid[row][col] if self.in_bounds(row, col) else None

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def render(self, style="standard"):
        separator = STYLE_SEPARATORS.get(style, " ")
        width = 1 + len(separator)
        lines = ["   " + "".join(chr(ord("a") + c).ljust(width) for c in range(COLS))]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "·").ljust(width) for c in range(COLS))
            lines.append(f"{r:>2} {cells}".rstrip())
            if r == 4:
                lines.append("    楚  河" + " " * (width * 3) + "汉  界")
            elif style == "expanded":
                lines.append("")
        return "\n".join(lines).rstrip()


class XiangqiGame:
    """Two-player xiangqi. player1 plays RED (moves first), player2 plays BLACK."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED_SIDE
        self.history = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.operation_log = []

    # ----- record handling -----
    def attach_record(self, game_id):
        self.game_id = game_id

    def start_record(self):
        if self.game_id is None and self.db is not None:
            import time
            now = time.time()
            self.game_id = self.db.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, now
            )
            self.start_time = now

    def move_tokens(self):
        return [f"{h[0]},{h[1]}-{h[2]},{h[3]}" for h in self.history]

    def save_progress(self):
        if self.game_id is not None and self.db is not None:
            self.db.save_moves(self.game_id, self.move_tokens())

    def replay(self, tokens):
        for token in tokens:
            match = re.fullmatch(r"(\d),(\d)-(\d),(\d)", token)
            if not match:
                raise ValueError(f"对局记录格式错误: {token}")
            fr, fc, tr, tc = (int(x) for x in match.groups())
            ok, message = self.make_move(fr, fc, tr, tc)
            if not ok:
                raise ValueError(f"对局记录无法恢复 ({token}): {message}")

    # ----- players and turns -----
    def player_for_side(self, side):
        return self.player1 if side == RED_SIDE else self.player2

    def current_player(self):
        return self.player_for_side(self.current_side)

    def _log(self, text):
        import time
        self.operation_log.append(f"[{time.strftime('%H:%M:%S')}] {text}")

    # ----- rule engine -----
    @staticmethod
    def _in_palace(row, col, red):
        if not (3 <= col <= 5):
            return False
        return 7 <= row <= 9 if red else 0 <= row <= 2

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

    def _pattern_ok(self, piece, fr, fc, tr, tc):
        """Movement pattern of each of the 16 pieces (7 kinds per side)."""
        grid = self.board.grid
        kind = piece.upper()
        red = piece.isupper()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return self._in_palace(tr, tc, red) and adr + adc == 1
        if kind == "A":
            return self._in_palace(tr, tc, red) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (red and tr < 5) or ((not red) and tr > 4):
                return False  # elephants may not cross the river
            return grid[fr + dr // 2][fc + dc // 2] is None  # eye must be free
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None  # horse leg must be free
        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            target = grid[tr][tc]
            between = self._count_between(fr, fc, tr, tc)
            return between == (0 if target is None else 1)
        if kind == "P":
            forward = -1 if red else 1
            if dr == forward and dc == 0:
                return True
            crossed = fr <= 4 if red else fr >= 5
            return crossed and dr == 0 and adc == 1
        return False

    def _find_king(self, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.board.grid[r][c] == target:
                    return r, c
        return None

    def kings_face_each_other(self):
        red_pos = self._find_king(True)
        black_pos = self._find_king(False)
        if red_pos is None or black_pos is None:
            return False
        if red_pos[1] != black_pos[1]:
            return False
        col = red_pos[1]
        lo, hi = sorted((red_pos[0], black_pos[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def _move_exposes_kings(self, fr, fc, tr, tc):
        grid = self.board.grid
        moving, captured = grid[fr][fc], grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        try:
            return self.kings_face_each_other()
        finally:
            grid[fr][fc] = moving
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not all(self.board.in_bounds(r, c) for r, c in
                   ((from_row, from_col), (to_row, to_col))):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and _side_of(target) == _side_of(piece):
            return False
        if not self._pattern_ok(piece, from_row, from_col, to_row, to_col):
            return False
        return not self._move_exposes_kings(from_row, from_col, to_row, to_col)

    def get_legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or _side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def has_legal_moves(self, side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or _side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(r, c, tr, tc):
                            return True
        return False

    def is_in_check(self, side):
        """True when the king of `side` can be captured by the opponent."""
        king = self._find_king(side == RED_SIDE)
        if king is None:
            return True
        for mv in self.get_legal_moves(_opposite(side)):
            if (mv[2], mv[3]) == king:
                return True
        return False

    # ----- moves -----
    def _apply_raw(self, fr, fc, tr, tc):
        grid = self.board.grid
        moving, captured = grid[fr][fc], grid[tr][tc]
        grid[tr][tc] = moving
        grid[fr][fc] = None
        return moving, captured

    def _undo_raw(self, fr, fc, tr, tc, moving, captured):
        grid = self.board.grid
        grid[fr][fc] = moving
        grid[tr][tc] = captured

    def make_move(self, fr, fc, tr, tc):
        """Execute a move for the side to move. Returns (accepted, message)."""
        if self.finished:
            return False, "对局已结束。"
        piece = self.board.piece_at(fr, fc)
        if piece is None:
            return False, "起点没有棋子。"
        if _side_of(piece) != self.current_side:
            return False, "这不是你的棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不符合该棋子的走法规则，或违反将帅不能照面的规则。"

        mover = self.current_side
        moving, captured = self._apply_raw(fr, fc, tr, tc)
        self.history.append((fr, fc, tr, tc, moving, captured))
        move_text = f"{_coord_text(fr, fc)}{_coord_text(tr, tc)}"
        self._log(f"{self.player_for_side(mover).name} 走 {move_text}")
        messages = [f"{self.player_for_side(mover).name} 走 {move_text}"]

        if captured is not None and captured.upper() == "K":
            self._finish(self.player_for_side(mover))
            messages.append("吃掉对方将/帅，对局结束。")
            return True, "\n".join(messages)

        self.current_side = _opposite(mover)
        if not self.has_legal_moves(self.current_side):
            self._finish(self.player_for_side(mover))
            messages.append("对方无合法走法（困毙），对局结束。")
            return True, "\n".join(messages)

        if self.is_in_check(self.current_side):
            messages.append("将军！")
        if self.game_id is not None and len(self.history) % self._cache_interval() == 0:
            self.save_progress()
        return True, "\n".join(messages)

    def _cache_interval(self):
        if self.config is None:
            return 5
        return self.config.cache_interval

    def forfeit(self):
        if self.finished:
            return False, "对局已结束。"
        loser = self.current_side
        winner = self.player_for_side(_opposite(loser))
        self._log(f"{self.player_for_side(loser).name} 认输")
        self._finish(winner)
        return True, f"{self.player_for_side(loser).name} 认输，{winner.name} 获胜。"

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self._log(f"对局结束，胜者：{winner.name}")
        if self.game_id is not None and self.db is not None:
            import time
            self.db.finish_game(
                self.game_id, winner.player_id, time.time(),
                len(self.history), self.move_tokens(),
            )

    # ----- evaluation and minimax (tips only) -----
    def evaluate(self):
        """Material and river-crossing evaluation from Red's perspective."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                red = piece.isupper()
                if kind == "P" and ((red and r <= 4) or ((not red) and r >= 5)):
                    value += 15
                score += value if red else -value
        return score

    def _search(self, depth, side):
        if depth == 0:
            return self.evaluate()
        moves = self.get_legal_moves(side)
        maximizing = side == RED_SIDE
        if not moves:
            return -WIN_SCORE if maximizing else WIN_SCORE
        best = None
        for fr, fc, tr, tc in moves:
            moving, captured = self._apply_raw(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                score = WIN_SCORE if maximizing else -WIN_SCORE
            else:
                score = self._search(depth - 1, _opposite(side))
            self._undo_raw(fr, fc, tr, tc, moving, captured)
            if best is None or (maximizing and score > best) or (not maximizing and score < best):
                best = score
        return best

    def get_tip(self):
        """Minimax (depth 2) suggestion. Only offered once at least 10 moves were played.
        Returns (move_tuple_or_None, message)."""
        if len(self.history) < TIP_MIN_MOVES:
            return None, f"提示功能在对局至少进行 {TIP_MIN_MOVES} 步后启用。"
        side = self.current_side
        maximizing = side == RED_SIDE
        moves = self.get_legal_moves(side)
        if not moves:
            return None, "当前无合法走法。"
        best_move, best_score = None, None
        for mv in moves:
            fr, fc, tr, tc = mv
            moving, captured = self._apply_raw(fr, fc, tr, tc)
            if captured is not None and captured.upper() == "K":
                score = WIN_SCORE if maximizing else -WIN_SCORE
            else:
                score = self._search(1, _opposite(side))
            self._undo_raw(fr, fc, tr, tc, moving, captured)
            if best_score is None or (maximizing and score > best_score) or \
                    (not maximizing and score < best_score):
                best_move, best_score = mv, score
        fr, fc, tr, tc = best_move
        text = f"建议走法：{_coord_text(fr, fc)}{_coord_text(tr, tc)}（评估分 {best_score}）"
        return best_move, text

    # ----- interaction -----
    def parse_move_text(self, text):
        match = MOVE_PATTERN.fullmatch(str(text).strip())
        if not match:
            return None
        fc = ord(match.group(1).lower()) - ord("a")
        fr = int(match.group(2))
        tc = ord(match.group(3).lower()) - ord("a")
        tr = int(match.group(4))
        return fr, fc, tr, tc

    def show_board(self):
        style = self.config.board_style if self.config is not None else "standard"
        print(self.board.render(style))
        side_name = "红方" if self.current_side == RED_SIDE else "黑方"
        print(f"第 {len(self.history)} 步  轮到 {side_name}："
              f"{self.current_player().name}")

    def play(self):
        """Interactive loop. Returns the winner Player, or None when suspended."""
        self.start_record()
        print(HELP_TEXT)
        try:
            while not self.finished:
                self.show_board()
                command = input("请输入走法或命令: ").strip()
                if not command:
                    continue
                lowered = command.lower()
                if lowered == "help":
                    print(HELP_TEXT)
                elif lowered == "tip":
                    _, message = self.get_tip()
                    print(message)
                elif lowered == "forfeit":
                    _, message = self.forfeit()
                    print(message)
                elif lowered in ("save", "quit", "exit"):
                    self.save_progress()
                    print("对局已暂存，可在“继续对局”中恢复。")
                    return None
                else:
                    parsed = self.parse_move_text(command)
                    if parsed is None:
                        print("走法格式错误，请输入如 b7e7 的格式。")
                        continue
                    _, message = self.make_move(*parsed)
                    print(message)
        except (EOFError, KeyboardInterrupt):
            print("\n检测到中断，对局已暂存，可在“继续对局”中恢复。")
            self.save_progress()
            return None
        self.show_board()
        return self.winner
