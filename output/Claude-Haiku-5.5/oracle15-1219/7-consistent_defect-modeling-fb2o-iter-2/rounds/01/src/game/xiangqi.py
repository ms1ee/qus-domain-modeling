"""Chinese chess (xiangqi) battle module."""

import re
import time

ROWS = 10
COLUMNS = 9
RED = "red"
BLACK = "black"
MOVE_LIMIT = 200
TIP_WINDOW = 10
MATE_SCORE = 100000
INFINITY = 10 ** 9
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 400, "R": 900, "C": 450, "P": 100}
PAWN_CROSSED_BONUS = 100
FLUSH_INTERVAL = 5
MOVE_PATTERN = re.compile(r"^\s*([A-Ia-i])(\d)\s*[-\s>]*\s*([A-Ia-i])(\d)\s*$")
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
COLOR_NAMES = {RED: "红方", BLACK: "黑方"}
HELP_TEXT = (
    "命令: 输入走法如 B2-B9 (或 B2 B9); tip 提示(最后10手可用); "
    "resign 认输; quit 保存并返回; help 帮助"
)


# ---------------------------------------------------------------------- #
# Pure rule functions operating on a 10x9 grid
# ---------------------------------------------------------------------- #
def piece_color(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(color, row, col):
    if not (3 <= col <= 5):
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _count_between(grid, fr, fc, tr, tc):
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


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check for the piece at (fr, fc) moving to (tr, tc)."""
    if not (0 <= fr < ROWS and 0 <= fc < COLUMNS and 0 <= tr < ROWS and 0 <= tc < COLUMNS):
        return False
    if fr == tr and fc == tc:
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = piece_color(piece)
    target = grid[tr][tc]
    if target is not None and piece_color(target) == color:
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
        if color == RED and tr < 5:
            return False
        if color == BLACK and tr > 4:
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":
        if not ((adr == 2 and adc == 1) or (adr == 1 and adc == 2)):
            return False
        if adr == 2:
            leg_row, leg_col = fr + dr // 2, fc
        else:
            leg_row, leg_col = fr, fc + dc // 2
        return grid[leg_row][leg_col] is None
    if kind in ("R", "C"):
        if fr != tr and fc != tc:
            return False
        between = _count_between(grid, fr, fc, tr, tc)
        if kind == "R":
            return between == 0
        if target is None:
            return between == 0
        return between == 1
    if kind == "P":
        forward = -1 if color == RED else 1
        if dr == forward and dc == 0:
            return True
        crossed = fr <= 4 if color == RED else fr >= 5
        return crossed and dr == 0 and adc == 1
    return False


def find_king(grid, color):
    target = "K" if color == RED else "k"
    for row in range(ROWS):
        for col in range(COLUMNS):
            if grid[row][col] == target:
                return (row, col)
    return None


def kings_face_each_other(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return _count_between(grid, red[0], red[1], black[0], black[1]) == 0


def is_square_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLUMNS):
            piece = grid[r][c]
            if piece is not None and piece_color(piece) == by_color:
                if pattern_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    if kings_face_each_other(grid):
        return True
    return is_square_attacked(grid, king[0], king[1], opposite(color))


def apply_move_to_grid(grid, fr, fc, tr, tc):
    new_grid = [row[:] for row in grid]
    new_grid[tr][tc] = new_grid[fr][fc]
    new_grid[fr][fc] = None
    return new_grid


def leaves_king_exposed(grid, fr, fc, tr, tc, color):
    return in_check(apply_move_to_grid(grid, fr, fc, tr, tc), color)


def generate_legal_moves(grid, color):
    moves = []
    for fr in range(ROWS):
        for fc in range(COLUMNS):
            piece = grid[fr][fc]
            if piece is None or piece_color(piece) != color:
                continue
            for tr in range(ROWS):
                for tc in range(COLUMNS):
                    if pattern_ok(grid, fr, fc, tr, tc) and not leaves_king_exposed(
                        grid, fr, fc, tr, tc, color
                    ):
                        moves.append((fr, fc, tr, tc))
    return moves


def evaluate(grid, root_color):
    """Material evaluation from root_color's perspective."""
    score = 0
    for row in range(ROWS):
        for col in range(COLUMNS):
            piece = grid[row][col]
            if piece is None:
                continue
            color = piece_color(piece)
            kind = piece.upper()
            value = PIECE_VALUES[kind]
            if kind == "P" and ((color == RED and row <= 4) or (color == BLACK and row >= 5)):
                value += PAWN_CROSSED_BONUS
            score += value if color == root_color else -value
    return score


def minimax(grid, to_move, depth, root_color):
    """Minimax search used only for advisory tips."""
    if depth == 0:
        return evaluate(grid, root_color)
    moves = generate_legal_moves(grid, to_move)
    if not moves:
        return -MATE_SCORE if to_move == root_color else MATE_SCORE
    maximizing = to_move == root_color
    best = -INFINITY if maximizing else INFINITY
    for fr, fc, tr, tc in moves:
        child = apply_move_to_grid(grid, fr, fc, tr, tc)
        score = minimax(child, opposite(to_move), depth - 1, root_color)
        if maximizing:
            best = max(best, score)
        else:
            best = min(best, score)
    return best


def format_square(row, col):
    return f"{chr(ord('A') + col)}{row}"


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 = Black back rank, row 9 = Red back rank."""

    ROWS = ROWS
    COLUMNS = COLUMNS

    def __init__(self, setup=True):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        if setup:
            self.setup_initial_position()

    def setup_initial_position(self):
        back = "rheakaehr"
        for col, ch in enumerate(back):
            self.grid[0][col] = ch
            self.grid[9][col] = ch.upper()
        for col in (1, 7):
            self.grid[2][col] = "c"
            self.grid[7][col] = "C"
        for col in (0, 2, 4, 6, 8):
            self.grid[3][col] = "p"
            self.grid[6][col] = "P"

    def in_bounds(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLUMNS

    def place_piece(self, row, col, piece):
        if not self.in_bounds(row, col):
            raise ValueError("坐标越界")
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if piece.upper() not in PIECE_VALUES:
            raise ValueError(f"无效棋子: {piece!r}")
        self.grid[row][col] = piece

    def _symbol(self, piece):
        return piece if piece is not None else "+"

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["    " + sep.join(chr(ord("A") + c) for c in range(COLUMNS))]
        for row in range(ROWS):
            cells = sep.join(self._symbol(self.grid[row][col]) for col in range(COLUMNS))
            lines.append(f"{row:>2}  {cells}")
            if row == 4:
                lines.append("    ====== 楚河 ====== 汉界 ======")
        return "\n".join(lines)


class XiangqiGame:
    """A xiangqi match. player1 plays Red (moves first), player2 plays Black."""

    GAME_TYPE = "xiangqi"

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.colors = {player1.player_id: RED, player2.player_id: BLACK}
        self.current_player = player1
        self.moves = []
        self.game_id = None
        self.finished = False
        self.winner = None
        self.operation_log = []
        self.last_message = ""

    # ------------------------------------------------------------------ #
    # State helpers
    # ------------------------------------------------------------------ #
    @property
    def current_color(self):
        return self.colors[self.current_player.player_id]

    def _other_player(self, player):
        return self.player2 if player.player_id == self.player1.player_id else self.player1

    def _player_by_id(self, player_id):
        for player in (self.player1, self.player2):
            if player.player_id == player_id:
                return player
        return None

    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def start(self):
        if self.game_id is None:
            self.game_id = self.db_manager.create_game_record(
                self.GAME_TYPE, self.player1.player_id, self.player2.player_id, time.time()
            )
        return self.game_id

    def move_sequence(self):
        return " ".join(move["coordinate"] for move in self.moves)

    def _log(self, operation_type, description):
        timestamp = time.time()
        self.operation_log.append(
            {"operation_type": operation_type, "description": description, "timestamp": timestamp}
        )
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, operation_type, description, timestamp)

    # ------------------------------------------------------------------ #
    # Validation
    # ------------------------------------------------------------------ #
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Movement pattern is correct and the mover's own king is not left exposed."""
        grid = self.board.grid
        if not pattern_ok(grid, from_row, from_col, to_row, to_col):
            return False
        color = piece_color(grid[from_row][from_col])
        return not leaves_king_exposed(grid, from_row, from_col, to_row, to_col, color)

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.match(text)
        if not match:
            return None
        from_col = ord(match.group(1).upper()) - ord("A")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).upper()) - ord("A")
        to_row = int(match.group(4))
        return from_row, from_col, to_row, to_col

    def tip_available(self):
        """Minimax tips are only offered during the last TIP_WINDOW moves of the game."""
        return len(self.moves) >= MOVE_LIMIT - TIP_WINDOW

    def suggest_move(self, depth=2):
        """Return ((from_row, from_col, to_row, to_col), score) or (None, None)."""
        color = self.current_color
        grid = self.board.grid
        best_move, best_score = None, None
        for fr, fc, tr, tc in generate_legal_moves(grid, color):
            child = apply_move_to_grid(grid, fr, fc, tr, tc)
            score = minimax(child, opposite(color), depth - 1, color)
            if best_score is None or score > best_score:
                best_move, best_score = (fr, fc, tr, tc), score
        return best_move, best_score

    # ------------------------------------------------------------------ #
    # Moves and persistence
    # ------------------------------------------------------------------ #
    def _apply_move(self, fr, fc, tr, tc, player):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        move = {
            "number": len(self.moves) + 1,
            "from": (fr, fc),
            "to": (tr, tc),
            "piece": piece,
            "captured": captured,
            "color": self.colors[player.player_id],
            "player_id": player.player_id,
            "coordinate": f"{format_square(fr, fc)}-{format_square(tr, tc)}",
            "timestamp": time.time(),
        }
        self.moves.append(move)
        return move

    def make_move(self, from_row, from_col, to_row, to_col):
        """Apply a legal move for the side to move. Returns True if accepted."""
        if self.finished:
            return False
        grid = self.board.grid
        if not self.board.in_bounds(from_row, from_col):
            return False
        piece = grid[from_row][from_col]
        if piece is None or piece_color(piece) != self.current_color:
            return False
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            return False
        self.start()
        mover = self.current_player
        move = self._apply_move(from_row, from_col, to_row, to_col, mover)
        self._log("move", f"{mover.name} 走子 {move['coordinate']}")
        if len(self.moves) % FLUSH_INTERVAL == 0:
            self.flush_moves()
        if in_check(self.board.grid, opposite(self.colors[mover.player_id])):
            self.last_message = "将军!"
        self.current_player = self._other_player(mover)
        return True

    def resign(self, player=None):
        if self.finished:
            return False
        self.start()
        loser = player or self.current_player
        self._log("resign", f"{loser.name} 认输")
        self._finish(self._other_player(loser))
        return True

    def _finish(self, winner):
        self.finished = True
        self.winner = winner
        self.start()
        self.flush_moves()
        self.db_manager.finish_game(
            self.game_id,
            winner.player_id if winner is not None else None,
            time.time(),
            len(self.moves),
            self.move_sequence(),
        )
        self._log("finish", f"对局结束，胜者: {winner.name if winner else '和棋'}")

    def flush_moves(self):
        if self.game_id is None:
            return
        rows = [
            {
                "move_number": m["number"],
                "player_id": m["player_id"],
                "color": m["color"],
                "coordinate": m["coordinate"],
                "timestamp": m["timestamp"],
            }
            for m in self.moves
        ]
        self.db_manager.save_moves(self.game_id, rows)

    def resume(self, game_id, saved_rows):
        """Restore an unfinished game from stored move rows."""
        self.game_id = game_id
        self.board = XiangqiBoard()
        self.moves = []
        self.finished = False
        self.winner = None
        self.current_player = self.player1
        for row in sorted(saved_rows, key=lambda r: r["move_number"]):
            parsed = self._parse_move(row["coordinate"])
            if parsed is None:
                raise ValueError(f"无效的历史走法: {row['coordinate']}")
            player = self._player_by_id(row["player_id"])
            if player is None:
                raise ValueError("对局玩家不存在")
            fr, fc, tr, tc = parsed
            if not self._is_valid_move(fr, fc, tr, tc):
                raise ValueError(f"历史走法不合法: {row['coordinate']}")
            self._apply_move(fr, fc, tr, tc, player)
            self.current_player = self._other_player(player)
        self._log("resume", "恢复未完成对局")

    # ------------------------------------------------------------------ #
    # Interaction
    # ------------------------------------------------------------------ #
    def show(self):
        print(self.board.render(self._display_style()))
        print(
            f"第 {len(self.moves) + 1} 手 | 当前走方: {self.current_player.name} "
            f"({COLOR_NAMES[self.current_color]})"
        )
        if self.last_message:
            print(self.last_message)
            self.last_message = ""

    def _show_tip(self):
        if not self.tip_available():
            print(f"提示仅在最后 {TIP_WINDOW} 手（第 {MOVE_LIMIT - TIP_WINDOW + 1} 手起）可用。")
            return
        move, score = self.suggest_move()
        if move is None:
            print("当前没有可用走法。")
        else:
            print(f"参考走法: {format_square(move[0], move[1])}-{format_square(move[2], move[3])} "
                  f"(评估 {score}，仅供参考)")

    def _show_result(self):
        if self.winner is not None:
            print(f"对局结束! 胜者: {self.winner.name}")
        else:
            print("对局结束，和棋。")

    def run(self):
        """Interactive loop. Returns the winner Player, None for draw, or None if suspended."""
        self.start()
        while not self.finished:
            color = self.current_color
            if not generate_legal_moves(self.board.grid, color):
                if in_check(self.board.grid, color):
                    print("被将死，判负。")
                else:
                    print("无子可动，判负。")
                self._finish(self._other_player(self.current_player))
                break
            if len(self.moves) >= MOVE_LIMIT:
                print("已达到回合上限，判和。")
                self._finish(None)
                break
            self.show()
            try:
                text = input("请输入走法如 B2-B9 或命令 [tip/resign/help/quit]: ").strip()
            except EOFError:
                text = "quit"
            command = text.lower()
            if command in ("quit", "exit", "q", "save"):
                self.flush_moves()
                self._log("suspend", "对局暂停，已保存进度")
                print("对局已保存，可通过“继续对局”恢复。")
                return None
            if command in ("resign", "giveup"):
                self.resign()
                continue
            if command in ("tip", "t"):
                self._show_tip()
                continue
            if command in ("help", "h", "?"):
                print(HELP_TEXT)
                continue
            parsed = self._parse_move(text)
            if parsed is None:
                print("走法格式错误，请输入如 B2-B9 的走法。")
                continue
            fr, fc, tr, tc = parsed
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
            elif piece_color(piece) != color:
                print("该棋子不属于当前走方。")
            elif not self.make_move(fr, fc, tr, tc):
                print("走法不合法。")
        self._show_result()
        return self.winner
