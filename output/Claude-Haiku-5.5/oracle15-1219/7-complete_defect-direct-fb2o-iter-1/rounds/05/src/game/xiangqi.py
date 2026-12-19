"""Chinese Chess (Xiangqi) battle module with a piece movement rule engine."""
import re
import time

from ui.renderer import render_xiangqi

ROWS = 10
COLS = 9
RED_SIDE = "red"
BLACK_SIDE = "black"
COL_LETTERS = "ABCDEFGHI"
SQUARE_PATTERN = re.compile(r"\s*([A-Ia-i])(\d)\s*")
MOVE_PATTERN = re.compile(r"\s*([A-Ia-i]\d)\s*[-\s]\s*([A-Ia-i]\d)\s*")
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
WIN_SCORE = 100000
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
FLUSH_INTERVAL = 5

INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: {1: "c", 7: "c"},
    3: {0: "p", 2: "p", 4: "p", 6: "p", 8: "p"},
    6: {0: "P", 2: "P", 4: "P", 6: "P", 8: "P"},
    7: {1: "C", 7: "C"},
    9: "RHEAKAEHR",
}


# ----- module-level rule helpers -----
def piece_side(piece):
    return RED_SIDE if piece.isupper() else BLACK_SIDE


def opposite(side):
    return BLACK_SIDE if side == RED_SIDE else RED_SIDE


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, side):
    if col < 3 or col > 5:
        return False
    if side == RED_SIDE:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, side):
    return row <= 4 if side == RED_SIDE else row >= 5


def count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
    count = 0
    if fr == tr:
        for col in range(min(fc, tc) + 1, max(fc, tc)):
            if grid[fr][col] is not None:
                count += 1
    elif fc == tc:
        for row in range(min(fr, tr) + 1, max(fr, tr)):
            if grid[row][fc] is not None:
                count += 1
    return count


def is_piece_move_legal(grid, fr, fc, tr, tc):
    """Movement rule for the piece on (fr, fc) (ignores whether the mover's king is exposed)."""
    if not (in_board(fr, fc) and in_board(tr, tc)):
        return False
    piece = grid[fr][fc]
    if piece is None or (fr == tr and fc == tc):
        return False
    target = grid[tr][tc]
    side = piece_side(piece)
    if target is not None and piece_side(target) == side:
        return False
    dr, dc = tr - fr, tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "R":
        if fr != tr and fc != tc:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":
        if fr != tr and fc != tc:
            return False
        between = count_between(grid, fr, fc, tr, tc)
        return between == 0 if target is None else between == 1
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        leg_row, leg_col = (fr + dr // 2, fc) if adr == 2 else (fr, fc + dc // 2)
        return grid[leg_row][leg_col] is None
    if kind == "E":
        if adr != 2 or adc != 2:
            return False
        if side == RED_SIDE and tr < 5:
            return False
        if side == BLACK_SIDE and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "A":
        return adr == 1 and adc == 1 and in_palace(tr, tc, side)
    if kind == "K":
        return adr + adc == 1 and in_palace(tr, tc, side)
    if kind == "P":
        forward = 1 if side == BLACK_SIDE else -1
        if dr == forward and dc == 0:
            return True
        if dr == 0 and adc == 1 and crossed_river(fr, side):
            return True
        return False
    return False


def find_king(grid, side):
    target = "K" if side == RED_SIDE else "k"
    for row in range(ROWS):
        for col in range(COLS):
            if grid[row][col] == target:
                return (row, col)
    return None


def kings_face(grid):
    red_king = find_king(grid, RED_SIDE)
    black_king = find_king(grid, BLACK_SIDE)
    if red_king is None or black_king is None:
        return False
    if red_king[1] != black_king[1]:
        return False
    return count_between(grid, red_king[0], red_king[1], black_king[0], black_king[1]) == 0


def is_attacked(grid, row, col, by_side):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and piece_side(piece) == by_side:
                if is_piece_move_legal(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, side):
    king = find_king(grid, side)
    if king is None:
        return True
    if kings_face(grid):
        return True
    return is_attacked(grid, king[0], king[1], opposite(side))


def apply_to_copy(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def legal_moves(grid, side):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLS):
            piece = grid[fr][fc]
            if piece is None or piece_side(piece) != side:
                continue
            for tr in range(ROWS):
                for tc in range(COLS):
                    if is_piece_move_legal(grid, fr, fc, tr, tc):
                        if not in_check(apply_to_copy(grid, fr, fc, tr, tc), side):
                            moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid):
    """Static evaluation from Red's perspective (positive favours Red)."""
    score = 0
    for row in range(ROWS):
        for col in range(COLS):
            piece = grid[row][col]
            if piece is None:
                continue
            side = piece_side(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and crossed_river(row, side):
                value += 10
            if kind in ("H", "C") and 2 <= col <= 6:
                value += 5
            score += value if side == RED_SIDE else -value
    return score


def minimax(grid, depth, side):
    """Minimax search. Red maximises, Black minimises."""
    if depth <= 0:
        return evaluate(grid)
    moves = legal_moves(grid, side)
    if not moves:
        return -WIN_SCORE if side == RED_SIDE else WIN_SCORE
    if side == RED_SIDE:
        best = float("-inf")
        for fr, fc, tr, tc in moves:
            best = max(best, minimax(apply_to_copy(grid, fr, fc, tr, tc), depth - 1, BLACK_SIDE))
        return best
    best = float("inf")
    for fr, fc, tr, tc in moves:
        best = min(best, minimax(apply_to_copy(grid, fr, fc, tr, tc), depth - 1, RED_SIDE))
    return best


def _parse_square(text):
    match = SQUARE_PATTERN.fullmatch(text)
    if not match:
        return None
    col = COL_LETTERS.index(match.group(1).upper())
    row = int(match.group(2))
    if not in_board(row, col):
        return None
    return (row, col)


class XiangqiBoard:
    """10x9 board. grid[row][col] is None or a piece code (uppercase Red, lowercase Black)."""

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial()

    def setup_initial(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        for row, layout in INITIAL_LAYOUT.items():
            if isinstance(layout, str):
                for col, piece in enumerate(layout):
                    self.grid[row][col] = piece
            else:
                for col, piece in layout.items():
                    self.grid[row][col] = piece

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece if piece else None

    def get_piece(self, row, col):
        return self.grid[row][col]


class XiangqiGame:
    """A two-player Xiangqi battle. Player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.game_id = None
        self.start_time = None
        self.current_side = RED_SIDE
        self.move_history = []  # list of (fr, fc, tr, tc)
        self.finished = False
        self.winner_id = None
        self.operation_log = []
        self.last_warning = None
        self._replaying = False

    # ----- helpers -----
    def _player_of(self, side):
        return self.player1 if side == RED_SIDE else self.player2

    def _side_name(self, side):
        return "红方" if side == RED_SIDE else "黑方"

    def _notation(self, fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        """Parse 'B2-B3' (or 'B2 B3') into (fr, fc, tr, tc); None if malformed."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        source = _parse_square(match.group(1))
        target = _parse_square(match.group(2))
        if source is None or target is None:
            return None
        return (source[0], source[1], target[0], target[1])

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        if not is_piece_move_legal(grid, from_row, from_col, to_row, to_col):
            return False
        new_grid = apply_to_copy(grid, from_row, from_col, to_row, to_col)
        return not in_check(new_grid, piece_side(piece))

    def _flush_moves(self):
        if self.game_id is None:
            return
        self.db_manager.save_move_cache(
            self.game_id, [self._notation(*move) for move in self.move_history]
        )

    def _finish(self, winner_id):
        if self.finished:
            return
        self._flush_moves()
        self.finished = True
        self.winner_id = winner_id
        if self.game_id is not None:
            sequence = " ".join(self._notation(*move) for move in self.move_history)
            self.db_manager.finish_game(
                self.game_id, winner_id, time.time(), len(self.move_history), sequence
            )
            if self.config_manager is not None and self.config_manager.get_unfinished_game_id() == self.game_id:
                self.config_manager.set_unfinished_game_id(None)

    # ----- lifecycle -----
    def start(self):
        if self.game_id is not None:
            return self.game_id
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        if self.config_manager is not None:
            self.config_manager.set_unfinished_game_id(self.game_id)
        return self.game_id

    def replay_moves(self, notations):
        self._replaying = True
        try:
            for notation in notations:
                move = self._parse_move(notation)
                if move is None:
                    raise ValueError(f"无效的历史走法: {notation}")
                self.apply_move(*move)
        finally:
            self._replaying = False

    # ----- actions -----
    def legal_moves(self):
        return legal_moves(self.board.grid, self.current_side)

    def apply_move(self, from_row, from_col, to_row, to_col):
        """Apply a move for the side to move. Returns 'win' or 'continue'."""
        piece = self.board.get_piece(from_row, from_col) if in_board(from_row, from_col) else None
        if piece is None or piece_side(piece) != self.current_side:
            raise ValueError("该位置不是你的棋子")
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            raise ValueError("非法走法，请检查棋子走法或是否会导致己方被将军")
        mover = self.current_side
        captured = self.board.get_piece(to_row, to_col)
        self.board.place_piece(to_row, to_col, piece)
        self.board.place_piece(from_row, from_col, None)
        self.move_history.append((from_row, from_col, to_row, to_col))
        self.operation_log.append(
            f"{self._side_name(mover)} {self._notation(from_row, from_col, to_row, to_col)}"
            + (f" 吃{captured}" if captured else "")
        )
        self.last_warning = None

        if captured is not None and captured.upper() == "K":
            self._finish(self._player_of(mover).player_id)
            return "win"

        opponent = opposite(mover)
        self.current_side = opponent
        if not legal_moves(self.board.grid, opponent):
            self._finish(self._player_of(mover).player_id)
            return "win"
        if in_check(self.board.grid, opponent):
            self.last_warning = "将军！"
        if not self._replaying and len(self.move_history) % FLUSH_INTERVAL == 0:
            self._flush_moves()
        return "continue"

    def is_tip_available(self):
        """Minimax tips are only offered from the 10th move onward (late-game stage)."""
        return len(self.move_history) >= TIP_MIN_MOVES

    def get_tip(self):
        """Best move for the side to move using minimax; None if tips are not yet available."""
        if self.finished or not self.is_tip_available():
            return None
        side = self.current_side
        best_move = None
        best_score = float("-inf") if side == RED_SIDE else float("inf")
        for fr, fc, tr, tc in legal_moves(self.board.grid, side):
            child = apply_to_copy(self.board.grid, fr, fc, tr, tc)
            score = minimax(child, TIP_DEPTH - 1, opposite(side))
            if (side == RED_SIDE and score > best_score) or (side == BLACK_SIDE and score < best_score):
                best_score = score
                best_move = (fr, fc, tr, tc)
        if best_move is None:
            return None
        return self._notation(*best_move)

    def resign(self):
        loser = self.current_side
        winner = self._player_of(opposite(loser))
        self.operation_log.append(f"{self._side_name(loser)} 认输")
        self._finish(winner.player_id)
        return winner

    # ----- interaction -----
    def play(self, input_func=input, output_func=print):
        """Run the interactive loop. Returns 'finished' or 'suspended'."""
        if self.game_id is None:
            self.start()
        style = self.config_manager.get_display_style() if self.config_manager else "standard"
        while not self.finished:
            output_func(render_xiangqi(self.board.grid, style))
            player = self._player_of(self.current_side)
            output_func(f"当前回合: {player.name} ({self._side_name(self.current_side)})")
            if self.last_warning:
                output_func(self.last_warning)
            try:
                raw = input_func("请输入走法(如 B2-B3)，或输入 tip 提示 / resign 认输 / quit 保存退出: ")
            except EOFError:
                raw = "quit"
            raw = (raw or "").strip()
            lowered = raw.lower()
            if lowered in ("quit", "exit"):
                self._flush_moves()
                return "suspended"
            if lowered == "resign":
                winner = self.resign()
                output_func(f"{player.name} 认输，{winner.name} 获胜！")
                continue
            if lowered == "tip":
                tip = self.get_tip()
                if tip is None:
                    output_func("提示仅在对局进行到第10步及以后提供。")
                else:
                    output_func(f"推荐走法(minimax 评估): {tip}")
                continue
            move = self._parse_move(raw)
            if move is None:
                output_func("走法格式错误，请输入如 B2-B3 的格式。")
                continue
            try:
                status = self.apply_move(*move)
            except ValueError as error:
                output_func(str(error))
                continue
            if status == "win":
                output_func(render_xiangqi(self.board.grid, style))
                output_func(f"对局结束，{player.name} 获胜！")
        output_func(render_xiangqi(self.board.grid, style))
        return "finished"
