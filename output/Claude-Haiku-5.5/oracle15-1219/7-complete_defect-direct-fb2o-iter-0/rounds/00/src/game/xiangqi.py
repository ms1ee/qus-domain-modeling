"""Chinese Chess (Xiangqi) game: board, movement rules, minimax tips and battle loop."""

import re
import time

ROWS = 10
COLS = 9
FILES = "abcdefghi"
RED = "red"
BLACK = "black"
RED_CHARS = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_CHARS = {"K": "将", "A": "士", "E": "象", "H": "马", "R": "车", "C": "炮", "P": "卒"}
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
MATE_SCORE = 100000
FLUSH_INTERVAL = 5
STYLE_SEPARATORS = {"compact": " ", "standard": "  ", "expanded": "   "}

_MOVE_RE = re.compile(r"^([a-iA-I])\s*(\d)\s*([a-iA-I])\s*(\d)$")


def is_red(piece):
    return piece.isupper()


def side_of(piece):
    return RED if is_red(piece) else BLACK


def in_palace(row, col, red):
    rows = range(7, 10) if red else range(0, 3)
    return row in rows and 3 <= col <= 5


def parse_xiangqi_move(text):
    """Parse e.g. 'b2e2' into (from_row, from_col, to_row, to_col). Returns None if invalid."""
    if not isinstance(text, str):
        return None
    match = _MOVE_RE.match(text.strip())
    if not match:
        return None
    fc = FILES.index(match.group(1).lower())
    fr = int(match.group(2))
    tc = FILES.index(match.group(3).lower())
    tr = int(match.group(4))
    if not (0 <= fr < ROWS and 0 <= tr < ROWS):
        return None
    return fr, fc, tr, tc


def format_xiangqi_move(fr, fc, tr, tc):
    return f"{FILES[fc]}{fr}{FILES[tc]}{tr}"


class XiangqiBoard:
    """9x10 board. grid[row][col], None = empty; row 0 = Black's back rank."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def clear(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]

    def setup_initial(self):
        self.clear()
        back_rank = "rheakaehr"
        for col, code in enumerate(back_rank):
            self.grid[0][col] = code
            self.grid[9][col] = code.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, STYLE_SEPARATORS["standard"])
        expanded = style == "expanded"
        lines = ["  " + sep.join(FILES)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.grid[r][c]
                if piece is None:
                    cells.append("+")
                elif is_red(piece):
                    cells.append(RED_CHARS[piece.upper()])
                else:
                    cells.append(BLACK_CHARS[piece.upper()])
            lines.append(f"{r} " + sep.join(cells))
            if r == 4:
                lines.append("  ~~~~~~~ 楚 河 ~~~~~~~ 汉 界 ~~~~~~~")
            elif expanded and r < ROWS - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """A two-player Xiangqi match. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.moves = []                 # (fr, fc, tr, tc, piece, captured)
        self.game_id = None
        self.current_side = RED
        self.start_time = None
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.last_move_gives_check = False
        self.operation_log = []
        self._log_cache = []
        self._pending_moves = 0
        self.input_func = input
        self.output_func = print

    # ----- basic helpers -----
    def player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    @staticmethod
    def _opposite(side):
        return BLACK if side == RED else RED

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_style()

    def _out(self, text=""):
        self.output_func(text)

    def move_sequence_text(self):
        return " ".join(format_xiangqi_move(m[0], m[1], m[2], m[3]) for m in self.moves)

    @staticmethod
    def _in_board(r, c):
        return 0 <= r < ROWS and 0 <= c < COLS

    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Count pieces strictly between two aligned squares."""
        if fr == tr:
            lo, hi = sorted((fc, tc))
            return sum(1 for c in range(lo + 1, hi) if grid[fr][c] is not None)
        if fc == tc:
            lo, hi = sorted((fr, tr))
            return sum(1 for r in range(lo + 1, hi) if grid[r][fc] is not None)
        return 0

    # ----- movement rules -----
    def _raw_move_ok(self, grid, fr, fc, tr, tc):
        """Piece-movement rule check without considering check/self-check."""
        if not (self._in_board(fr, fc) and self._in_board(tr, tc)):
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
        dr, dc = tr - fr, tc - fc
        ar, ac = abs(dr), abs(dc)

        if kind == "K":
            if ar + ac == 1 and in_palace(tr, tc, red):
                return True
            # Flying general: kings face each other on an open file.
            if (fc == tc and target is not None and target.upper() == "K"
                    and self._count_between(grid, fr, fc, tr, tc) == 0):
                return True
            return False

        if kind == "A":
            return ar == 1 and ac == 1 and in_palace(tr, tc, red)

        if kind == "E":
            if ar != 2 or ac != 2:
                return False
            if grid[fr + dr // 2][fc + dc // 2] is not None:
                return False
            return tr >= 5 if red else tr <= 4

        if kind == "H":
            if (ar, ac) == (2, 1):
                return grid[fr + dr // 2][fc] is None
            if (ar, ac) == (1, 2):
                return grid[fr][fc + dc // 2] is None
            return False

        if kind == "R":
            if dr != 0 and dc != 0:
                return False
            return self._count_between(grid, fr, fc, tr, tc) == 0

        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            return between == 0 if target is None else between == 1

        if kind == "P":
            if red:
                if dr == -1 and dc == 0:
                    return True
                return fr <= 4 and dr == 0 and ac == 1
            if dr == 1 and dc == 0:
                return True
            return fr >= 5 and dr == 0 and ac == 1

        return False

    def _find_king(self, grid, red):
        target = "K" if red else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if grid[r][c] == target:
                    return r, c
        return None

    def _is_attacked(self, grid, row, col, by_red):
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and is_red(piece) == by_red:
                    if self._raw_move_ok(grid, r, c, row, col):
                        return True
        return False

    def _in_check(self, grid, red):
        king = self._find_king(grid, red)
        if king is None:
            return False
        return self._is_attacked(grid, king[0], king[1], not red)

    @staticmethod
    def _copy_with_move(grid, fr, fc, tr, tc):
        new_grid = [row[:] for row in grid]
        new_grid[tr][tc] = new_grid[fr][fc]
        new_grid[fr][fc] = None
        return new_grid

    def _leaves_king_safe(self, grid, fr, fc, tr, tc):
        piece = grid[fr][fc]
        new_grid = self._copy_with_move(grid, fr, fc, tr, tc)
        return not self._in_check(new_grid, is_red(piece))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        grid = self.board.grid
        if not self._raw_move_ok(grid, from_row, from_col, to_row, to_col):
            return False
        return self._leaves_king_safe(grid, from_row, from_col, to_row, to_col)

    def _pseudo_moves(self, grid, red):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None or is_red(piece) != red:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._raw_move_ok(grid, r, c, tr, tc):
                            moves.append((r, c, tr, tc))
        return moves

    def _legal_moves(self, grid, red):
        return [m for m in self._pseudo_moves(grid, red)
                if self._leaves_king_safe(grid, *m)]

    # ----- state changes -----
    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        self.moves.append((fr, fc, tr, tc, piece, captured))
        self.can_undo = True
        self.current_side = self._opposite(side_of(piece))
        return piece, captured

    def _set_winner(self, side):
        self.winner = self.player_for_side(side)
        self.finished = True

    def _after_move(self, mover, captured):
        """Decide whether the move ends the game (king captured, or opponent has no legal move)."""
        if captured is not None and captured.upper() == "K":
            self._set_winner(mover)
            return
        opponent = self._opposite(mover)
        if not self._legal_moves(self.board.grid, opponent == RED):
            self._set_winner(mover)
        self.last_move_gives_check = self._in_check(self.board.grid, opponent == RED)

    def _log(self, text):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {text}")
        self._log_cache.append((text, int(time.time())))

    def make_move(self, fr, fc, tr, tc):
        """Make a legal move for the side to move. Returns True if accepted."""
        if self.finished or not self._in_board(fr, fc):
            return False
        piece = self.board.get_piece(fr, fc)
        if piece is None or side_of(piece) != self.current_side:
            return False
        if not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover = side_of(piece)
        _, captured = self._apply(fr, fc, tr, tc)
        name = "红" if mover == RED else "黑"
        self._log(f"{name} {format_xiangqi_move(fr, fc, tr, tc)}")
        self._after_move(mover, captured)
        return True

    def undo(self):
        """Undo only the last move."""
        if self.finished or not self.moves or not self.can_undo:
            return False
        fr, fc, tr, tc, piece, captured = self.moves.pop()
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.current_side = side_of(piece)
        self.can_undo = False
        self.last_move_gives_check = False
        self._log(f"撤销 {format_xiangqi_move(fr, fc, tr, tc)}")
        return True

    def forfeit(self, side=None):
        if self.finished:
            return False
        loser = self.current_side if side is None else side
        self._set_winner(self._opposite(loser))
        self._log(f"{'红' if loser == RED else '黑'}方认输")
        return True

    # ----- evaluation and tips (minimax) -----
    @staticmethod
    def evaluate(grid):
        """Material-based evaluation from Red's perspective."""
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
                        value += 50
                    elif not is_red(piece) and r >= 5:
                        value += 50
                score += value if is_red(piece) else -value
        return score

    def _minimax(self, grid, depth, red_to_move):
        if depth == 0 or self._find_king(grid, True) is None or self._find_king(grid, False) is None:
            return self.evaluate(grid)
        moves = self._legal_moves(grid, red_to_move)
        if not moves:
            return -MATE_SCORE if red_to_move else MATE_SCORE
        scores = [self._minimax(self._copy_with_move(grid, *mv), depth - 1, not red_to_move)
                  for mv in moves]
        return max(scores) if red_to_move else min(scores)

    def get_tip(self, depth=2):
        """Suggest a move for the side to move using minimax search. Returns move tuple or None."""
        grid = self.board.grid
        red = self.current_side == RED
        moves = self._legal_moves(grid, red)
        if not moves:
            return None
        best_move, best_score = None, None
        for mv in moves:
            score = self._minimax(self._copy_with_move(grid, *mv), depth - 1, not red)
            if best_score is None or (red and score > best_score) or (not red and score < best_score):
                best_move, best_score = mv, score
        return best_move

    # ----- persistence -----
    def start(self):
        if self.game_id is None:
            self.board.setup_initial()
            self.moves = []
            self.current_side = RED
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)

    def restore(self, game_id, move_sequence):
        """Rebuild an unfinished game from its stored move sequence."""
        self.game_id = game_id
        self.board.setup_initial()
        self.moves = []
        self.current_side = RED
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.last_move_gives_check = False
        for token in (move_sequence or "").split():
            parsed = parse_xiangqi_move(token)
            if parsed is None:
                raise ValueError(f"Corrupted move token: {token}")
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None or side_of(piece) != self.current_side or \
                    not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError(f"Illegal move in stored sequence: {token}")
            mover = side_of(piece)
            _, captured = self._apply(fr, fc, tr, tc)
            self._after_move(mover, captured)
            if self.finished:
                break
        return True

    def flush(self):
        if self.game_id is None or self.db_manager is None:
            return
        self.db_manager.save_progress(self.game_id, self.move_sequence_text(), len(self.moves))
        if self._log_cache:
            self.db_manager.add_operation_logs(self.game_id, self._log_cache)
            self._log_cache = []
        self._pending_moves = 0

    def _finish_record(self):
        if self.game_id is None:
            return
        self.flush()
        winner_id = self.winner.player_id if self.winner is not None else None
        self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                    len(self.moves), self.move_sequence_text())

    # ----- interaction -----
    def render(self):
        self._out(self.board.render(self._style()))

    def _prompt(self):
        player = self.player_for_side(self.current_side)
        side_name = "红" if self.current_side == RED else "黑"
        return (f"[{player.name} ({side_name})] 请输入走法(如 b2e2)，"
                f"或输入 tip/undo/forfeit/save/help: ")

    def _print_help(self):
        self._out("命令说明：走法格式为 起点列+行 终点列+行，列a-i，行0-9，例如 b2e2；"
                  "tip 提示(minimax)；undo 悔棋(仅上一步)；forfeit 认输；save 保存退出；help 帮助。")

    def play(self):
        """Run the battle loop. Returns 'finished' or 'suspended'."""
        self.start()
        self._print_help()
        while not self.finished:
            self.render()
            try:
                raw = self.input_func(self._prompt()).strip()
            except (EOFError, KeyboardInterrupt):
                self._out("\n对局已暂存，可通过'继续对局'恢复。")
                self.flush()
                return "suspended"

            command = raw.lower()
            if command in ("save", "exit", "quit"):
                self.flush()
                self._out("对局已保存，可稍后通过'继续对局'恢复。")
                return "suspended"
            if command == "undo":
                self._out("已悔棋。" if self.undo() else "当前无法悔棋（仅可撤销上一步）。")
                continue
            if command == "forfeit":
                self.forfeit()
                continue
            if command == "tip":
                move = self.get_tip()
                if move is None:
                    self._out("当前没有可用走法。")
                else:
                    self._out(f"推荐走法：{format_xiangqi_move(*move)}")
                continue
            if command == "help":
                self._print_help()
                continue

            parsed = parse_xiangqi_move(raw)
            if parsed is None:
                self._out("输入无效：请使用如 b2e2 的走法格式（列a-i，行0-9）。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                self._out("起点没有棋子，请重新输入。")
                continue
            if side_of(piece) != self.current_side:
                self._out("这不是你的棋子，请重新输入。")
                continue
            if not self.make_move(fr, fc, tr, tc):
                self._out("该走法不符合规则（或会使己方将帅被将军），请重新输入。")
                continue

            self._pending_moves += 1
            if self._pending_moves >= FLUSH_INTERVAL:
                self.flush()
            if self.last_move_gives_check and not self.finished:
                self._out("将军！")

        self._finish_record()
        self.render()
        if self.winner is not None:
            self._out(f"对局结束：{self.winner.name} 获胜！")
        else:
            self._out("对局结束。")
        return "finished"
