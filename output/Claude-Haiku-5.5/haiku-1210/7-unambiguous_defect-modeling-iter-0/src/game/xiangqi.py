"""Chinese Chess (Xiangqi) battle module with full move rules and minimax tips."""

import re
import time

XIANGQI_ROWS = 10
XIANGQI_COLS = 9
RED = "red"
BLACK = "black"
PIECE_NAMES = {
    "K": ("帅", "将"),
    "A": ("仕", "士"),
    "E": ("相", "象"),
    "H": ("马", "马"),
    "R": ("车", "车"),
    "C": ("炮", "炮"),
    "P": ("兵", "卒"),
}
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
MATE_SCORE = 100000
FLUSH_INTERVAL = 5
TIP_DEPTH = 2
XIANGQI_CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 5}
MOVE_TEXT_PATTERN = re.compile(r"^\s*([A-Ia-i])\s*(\d)\s*[-\s,]*\s*([A-Ia-i])\s*(\d)\s*$")
TOKEN_PATTERN = re.compile(r"^(\d),(\d):(\d),(\d)$")


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent_of(color):
    return BLACK if color == RED else RED


def in_bounds(row, col):
    return 0 <= row < XIANGQI_ROWS and 0 <= col < XIANGQI_COLS


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def own_side(color, row):
    """True when the row is on the player's own half of the board."""
    if color == RED:
        return row >= 5
    return row <= 4


def crossed_river(color, row):
    if color == RED:
        return row <= 4
    return row >= 5


def format_move_token(from_row, from_col, to_row, to_col):
    return "%d,%d:%d,%d" % (from_row, from_col, to_row, to_col)


def parse_move_token(token):
    """Parse 'r,c:r,c' into ((fr, fc), (tr, tc)) or None."""
    match = TOKEN_PATTERN.match(token or "")
    if match is None:
        return None
    fr, fc, tr, tc = (int(g) for g in match.groups())
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return None
    return (fr, fc), (tr, tc)


def parse_move_text(text):
    """Parse user input such as 'B2 B4' (columns A-I, rows 0-9) into a 4-tuple."""
    if not isinstance(text, str):
        return None
    match = MOVE_TEXT_PATTERN.match(text)
    if match is None:
        return None
    fc = ord(match.group(1).upper()) - ord("A")
    fr = int(match.group(2))
    tc = ord(match.group(3).upper()) - ord("A")
    tr = int(match.group(4))
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return None
    return fr, fc, tr, tc


def _cell_text(piece, style):
    width = XIANGQI_CELL_WIDTH.get(style, 3)
    if piece is None:
        symbol, visual = "·", 1
    elif style == "compact":
        symbol, visual = piece, 1
    else:
        names = PIECE_NAMES[piece.upper()]
        symbol = names[0] if color_of(piece) == RED else names[1]
        visual = 2
    return symbol + " " * max(0, width - visual)


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase codes are Black.
    """

    def __init__(self):
        self.rows = XIANGQI_ROWS
        self.columns = XIANGQI_COLS
        self.grid = [[None] * XIANGQI_COLS for _ in range(XIANGQI_ROWS)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None

    def setup_initial_position(self):
        back_black = ["r", "h", "e", "a", "k", "a", "e", "h", "r"]
        back_red = [p.upper() for p in back_black]
        for c, piece in enumerate(back_black):
            self.grid[0][c] = piece
        self.grid[2][1] = "c"
        self.grid[2][7] = "c"
        for c in range(0, 9, 2):
            self.grid[3][c] = "p"
        for c in range(0, 9, 2):
            self.grid[6][c] = "P"
        self.grid[7][1] = "C"
        self.grid[7][7] = "C"
        for c, piece in enumerate(back_red):
            self.grid[9][c] = piece

    def state_text(self):
        return "/".join("".join(cell or "." for cell in line) for line in self.grid)


class XiangqiGame:
    """A two-player Xiangqi match. Red is player1 (moves first), Black is player2."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.board.setup_initial_position()
        self.current_color = RED
        self.moves = []
        self.last_move = None
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self.result_reason = ""
        self.operation_log = []

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self.player_of(self.current_color)

    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_display_style()

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            for c in range(min(fc, tc) + 1, max(fc, tc)):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            for r in range(min(fr, tr) + 1, max(fr, tr)):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement rule of each piece, ignoring whether the own king is left in check."""
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return False
        if fr == tr and fc == tc:
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        target = grid[tr][tc]
        color = color_of(piece)
        if target is not None and color_of(target) == color:
            return False
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(color, tr, tc) and adr + adc == 1
        if kind == "A":
            return in_palace(color, tr, tc) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if not own_side(color, tr):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "H":
            if (adr, adc) == (2, 1):
                leg_row, leg_col = fr + dr // 2, fc
            elif (adr, adc) == (1, 2):
                leg_row, leg_col = fr, fc + dc // 2
            else:
                return False
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if fr != tr and fc != tc:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            if crossed_river(color, fr) and dr == 0 and adc == 1:
                return True
            return False
        return False

    def kings_face_each_other(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        return self._count_between(red_king[0], red_king[1], black_king[0], black_king[1]) == 0

    def is_in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        kr, kc = king
        enemy = opponent_of(color)
        grid = self.board.grid
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                piece = grid[r][c]
                if piece is not None and color_of(piece) == enemy:
                    if self._pseudo_legal(r, c, kr, kc):
                        return True
        return False

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        color = color_of(piece)
        captured = grid[to_row][to_col]
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            legal = not self.is_in_check(color) and not self.kings_face_each_other()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = captured
        return legal

    def legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(XIANGQI_ROWS):
            for fc in range(XIANGQI_COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(XIANGQI_ROWS):
                    for tc in range(XIANGQI_COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _execute(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _undo_raw(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    # ------------------------------------------------------------------
    # evaluation and tips (minimax used only for tips)
    # ------------------------------------------------------------------
    def evaluate(self):
        """Material and soldier-advancement score from Red's perspective."""
        score = 0
        grid = self.board.grid
        for r in range(XIANGQI_ROWS):
            for c in range(XIANGQI_COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                color = color_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(color, r):
                    value += 10
                score += value if color == RED else -value
        return score

    def _minimax(self, depth, color):
        if depth == 0:
            return self.evaluate()
        moves = self.legal_moves(color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        if color == RED:
            best = float("-inf")
            for move in moves:
                captured = self._execute(*move)
                value = self._minimax(depth - 1, BLACK)
                self._undo_raw(*move, captured)
                best = max(best, value)
        else:
            best = float("inf")
            for move in moves:
                captured = self._execute(*move)
                value = self._minimax(depth - 1, RED)
                self._undo_raw(*move, captured)
                best = min(best, value)
        return best

    def get_tip(self):
        color = self.current_color
        moves = self.legal_moves(color)
        if not moves:
            return "当前没有合法走法。"
        best_move, best_score = None, float("-inf")
        for move in moves:
            captured = self._execute(*move)
            value = self._minimax(TIP_DEPTH - 1, opponent_of(color))
            self._undo_raw(*move, captured)
            score = value if color == RED else -value
            if score > best_score:
                best_move, best_score = move, score
        fr, fc, tr, tc = best_move
        return "建议走法: %s%d -> %s%d (局势评分 %+.0f，仅供参考)" % (
            chr(ord("A") + fc), fr, chr(ord("A") + tc), tr, best_score if color == RED else -best_score
        )

    # ------------------------------------------------------------------
    # persistence and lifecycle
    # ------------------------------------------------------------------
    def move_sequence_text(self):
        return " ".join(self.moves)

    def _log(self, level, message):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append("[%s] %s: %s" % (stamp, level, message))
        if self.game_id is not None:
            self.db_manager.add_log(self.game_id, level, message, int(time.time()))

    def _flush(self):
        if self.game_id is None:
            return
        sequence = self.move_sequence_text()
        self.db_manager.update_game_progress(self.game_id, len(self.moves), sequence)
        self.db_manager.add_snapshot(
            self.game_id, len(self.moves), self.board.state_text(), int(time.time())
        )

    def start(self):
        self.start_time = int(time.time())
        self.game_id = self.db_manager.create_game_record(
            "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
        )
        self._log("INFO", "对局开始: %s(红) vs %s(黑)" % (self.player1.name, self.player2.name))

    def resume(self, game_id, move_tokens, start_time=None):
        """Restore an unfinished game by replaying its stored move sequence."""
        self.game_id = game_id
        self.start_time = start_time if start_time is not None else int(time.time())
        for token in move_tokens:
            parsed = parse_move_token(token)
            if parsed is None:
                raise ValueError("无法解析走法: %s" % token)
            (fr, fc), (tr, tc) = parsed
            if self.board.get_piece(fr, fc) is None:
                raise ValueError("走法 %s 的起点没有棋子" % token)
            self._execute(fr, fc, tr, tc)
            self.moves.append(token)
            self.current_color = opponent_of(self.current_color)
        self.last_move = None
        self._flush()
        self._log("INFO", "对局从异常中恢复，已重放 %d 手" % len(self.moves))

    def suspend(self):
        if self.finished or self.game_id is None:
            return
        self._flush()
        self._log("WARN", "对局暂存，等待恢复")

    def apply_move(self, from_row, from_col, to_row, to_col):
        """Apply a move of the side to move. Returns True when accepted."""
        if self.finished:
            return False
        piece = self.board.get_piece(from_row, from_col)
        if piece is None or color_of(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        self._execute(from_row, from_col, to_row, to_col)
        self.moves.append(format_move_token(from_row, from_col, to_row, to_col))
        self.last_move = (from_row, from_col, to_row, to_col)
        self.current_color = opponent_of(self.current_color)
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self._flush()
        self._log("INFO", "走子 %s%d->%s%d" % (
            chr(ord("A") + from_col), from_row, chr(ord("A") + to_col), to_row))
        self._check_terminal()
        return True

    def _check_terminal(self):
        side = self.current_color
        if self.legal_moves(side):
            return False
        mover = opponent_of(side)
        if self.is_in_check(side):
            self._finish(mover, "将死")
        else:
            self._finish(mover, "困毙（无子可动判负）")
        return True

    def forfeit(self):
        if self.finished:
            return False
        loser = self.current_color
        self._log("INFO", "%s 认输" % self.player_of(loser).name)
        self._finish(opponent_of(loser), "认输")
        return True

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner = self.player_of(winner_color)
        self.result_reason = reason
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id, self.winner.player_id, int(time.time()), len(self.moves),
                self.move_sequence_text(),
            )
            self._log("INFO", "对局结束: %s" % reason)

    # ------------------------------------------------------------------
    # display and interaction
    # ------------------------------------------------------------------
    def render(self, style=None):
        style = style or self._style()
        width = XIANGQI_CELL_WIDTH.get(style, 3)
        header = "    " + "".join(chr(ord("A") + c).ljust(width) for c in range(XIANGQI_COLS))
        lines = ["    黑方(上)", header.rstrip()]
        for r in range(XIANGQI_ROWS):
            cells = "".join(_cell_text(self.board.grid[r][c], style) for c in range(XIANGQI_COLS))
            lines.append("%3d " % r + cells.rstrip())
            if r == 4:
                middle = max(1, width * XIANGQI_COLS - 8)
                lines.append("    楚河" + " " * middle + "汉界")
        lines.append("    红方(下)")
        return "\n".join(lines)

    def display(self):
        print()
        print(self.render())
        if not self.finished:
            print("当前轮到: %s (%s)  已走 %d 手" % (
                self.current_player().name,
                "红" if self.current_color == RED else "黑",
                len(self.moves),
            ))
        if self.last_move is not None:
            fr, fc, tr, tc = self.last_move
            print("上一步: %s%d -> %s%d" % (chr(ord("A") + fc), fr, chr(ord("A") + tc), tr))

    def run(self):
        if self.game_id is None:
            self.start()
        while not self.finished:
            self.display()
            if self.is_in_check(self.current_color):
                print("当前处于被将军状态！")
            player = self.current_player()
            side = "红" if self.current_color == RED else "黑"
            text = input(
                "[%s(%s)] 请输入走法(如 B2 B4)，或 tip(提示) / forfeit(认输) / save(保存退出) / help: "
                % (player.name, side)
            ).strip()
            command = text.lower()
            if command in ("save", "quit", "exit", "q"):
                self.suspend()
                print("对局已保存，可在【继续对局】中恢复。")
                return "suspended"
            if command in ("forfeit", "resign", "认输"):
                self.forfeit()
                continue
            if command in ("tip", "提示"):
                print(self.get_tip())
                continue
            if command in ("help", "?", "帮助"):
                print("走法格式: 起点列字母+行号 终点列字母+行号，例如 B2 B4。")
                print("列 A-I 为从左到右，行 0-9 为从上到下（0 为黑方底线，9 为红方底线）。")
                continue
            parsed = parse_move_text(text)
            if parsed is None:
                print("输入格式错误：请使用“列字母A-I+行号0-9”格式，例如 B2 B4。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                print("起点没有棋子，请重新输入。")
                continue
            if color_of(piece) != self.current_color:
                print("这不是你的棋子，请重新输入。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("该走法不符合规则，或会导致己方被将军/老将照面。")
                continue
            self.apply_move(fr, fc, tr, tc)
        self.display()
        if self.winner is not None:
            print("对局结束：%s 获胜（%s）。" % (self.winner.name, self.result_reason))
        return "finished"
