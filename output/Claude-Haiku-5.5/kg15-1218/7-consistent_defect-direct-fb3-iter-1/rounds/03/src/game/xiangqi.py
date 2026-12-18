"""Chinese Chess (Xiangqi) battle module on a 9x10 board."""
import re
import time

ROWS = 10
COLS = 9
COL_LETTERS = "abcdefghi"
RED = "red"
BLACK = "black"
SPACING = {"compact": 1, "standard": 2, "expanded": 3}
MATE_SCORE = 100000
PIECE_VALUES = {"R": 900, "C": 450, "H": 400, "A": 200, "E": 200, "P": 100, "K": 0}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
STANDARD_LAYOUT = (
    "rheakaehr",
    ".........",
    ".c.....c.",
    "p.p.p.p.p",
    ".........",
    ".........",
    "P.P.P.P.P",
    ".C.....C.",
    ".........",
    "RHEAKAEHR",
)
FLUSH_INTERVAL = 5
MOVE_PATTERN = re.compile(r"\s*([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)\s*")


# ---- module-level rule helpers --------------------------------------------
def in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def in_palace(row, col, color):
    if not (3 <= col <= 5):
        return False
    return 7 <= row <= 9 if color == RED else 0 <= row <= 2


def on_own_side(row, col, color):
    return row >= 5 if color == RED else row <= 4


def count_between(grid, fr, fc, tr, tc):
    """Count pieces strictly between two squares on the same row or column."""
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


def pattern_ok(grid, fr, fc, tr, tc):
    """Movement-pattern check (blocking, palace, river rules) ignoring check legality."""
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return False
    if (fr, fc) == (tr, tc):
        return False
    piece = grid[fr][fc]
    if piece is None:
        return False
    color = color_of(piece)
    target = grid[tr][tc]
    if target is not None:
        if color_of(target) == color or target.upper() == "K":
            return False
    dr = tr - fr
    dc = tc - fc
    adr, adc = abs(dr), abs(dc)
    kind = piece.upper()

    if kind == "K":  # General/King: one step inside the palace
        return adr + adc == 1 and in_palace(tr, tc, color)
    if kind == "A":  # Advisor: one diagonal step inside the palace
        return adr == 1 and adc == 1 and in_palace(tr, tc, color)
    if kind == "E":  # Elephant: two diagonal steps, eye must be free, cannot cross river
        if adr != 2 or adc != 2 or not on_own_side(tr, tc, color):
            return False
        return grid[fr + dr // 2][fc + dc // 2] is None
    if kind == "H":  # Horse: L shape, leg must be free
        if (adr, adc) == (2, 1):
            leg = (fr + dr // 2, fc)
        elif (adr, adc) == (1, 2):
            leg = (fr, fc + dc // 2)
        else:
            return False
        return grid[leg[0]][leg[1]] is None
    if kind == "R":  # Chariot: straight line, no pieces between
        if dr != 0 and dc != 0:
            return False
        return count_between(grid, fr, fc, tr, tc) == 0
    if kind == "C":  # Cannon: straight line; quiet move needs 0 screens, capture needs exactly 1
        if dr != 0 and dc != 0:
            return False
        screens = count_between(grid, fr, fc, tr, tc)
        if target is None:
            return screens == 0
        return screens == 1
    if kind == "P":  # Soldier: forward; sideways only after crossing the river
        forward = -1 if color == RED else 1
        crossed = fr <= 4 if color == RED else fr >= 5
        if dc == 0 and dr == forward:
            return True
        if crossed and dr == 0 and adc == 1:
            return True
        return False
    return False


def find_king(grid, color):
    symbol = "K" if color == RED else "k"
    for r in range(ROWS):
        for c in range(COLS):
            if grid[r][c] == symbol:
                return r, c
    return None


def kings_face(grid):
    red = find_king(grid, RED)
    black = find_king(grid, BLACK)
    if red is None or black is None or red[1] != black[1]:
        return False
    return count_between(grid, red[0], red[1], black[0], black[1]) == 0


def is_attacked(grid, row, col, by_color):
    for r in range(ROWS):
        for c in range(COLS):
            piece = grid[r][c]
            if piece is not None and color_of(piece) == by_color:
                if pattern_ok(grid, r, c, row, col):
                    return True
    return False


def in_check(grid, color):
    king = find_king(grid, color)
    if king is None:
        return False
    return is_attacked(grid, king[0], king[1], opposite(color))


def apply_move_copy(grid, fr, fc, tr, tc):
    new = [row[:] for row in grid]
    new[tr][tc] = new[fr][fc]
    new[fr][fc] = None
    return new


def is_legal_after(grid, fr, fc, tr, tc):
    """True if the move leaves the mover's own general safe and kings not facing."""
    new = apply_move_copy(grid, fr, fc, tr, tc)
    color = color_of(grid[fr][fc])
    return not in_check(new, color) and not kings_face(new)


def parse_move_text(text):
    """Parse 'b2-e2', 'b2e2' or 'b2 e2' into (fr, fc, tr, tc). Returns None when invalid."""
    m = MOVE_PATTERN.fullmatch(text or "")
    if not m:
        return None
    fc = ord(m.group(1).lower()) - 97
    fr = int(m.group(2))
    tc = ord(m.group(3).lower()) - 97
    tr = int(m.group(4))
    if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
        return None
    return fr, fc, tr, tc


def square_text(row, col):
    return f"{COL_LETTERS[col]}{row}"


def move_text(fr, fc, tr, tc):
    return f"{square_text(fr, fc)}-{square_text(tr, tc)}"


# ---- board -----------------------------------------------------------------
class XiangqiBoard:
    ROWS = ROWS
    COLS = COLS

    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for r, line in enumerate(STANDARD_LAYOUT):
            for c, ch in enumerate(line):
                self.grid[r][c] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        """piece None clears the cell. Uppercase = Red, lowercase = Black."""
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def render(self, style="standard"):
        gap = SPACING.get(style, 2)
        pad = " " * (gap - 1)
        lines = ["    " + "".join(letter + pad for letter in COL_LETTERS).rstrip()]
        for r in range(ROWS):
            cells = "".join((self.grid[r][c] or "+") + pad for c in range(COLS))
            lines.append(f"{r:>3} " + cells.rstrip())
            if r == 4:
                lines.append("     楚  河" + " " * (gap * 3) + "汉  界")
        return "\n".join(lines)


# ---- game ------------------------------------------------------------------
class XiangqiGame:
    """Constructing the game does not start it or read input. Call play() to start.

    player1 plays Red (moves first), player2 plays Black.
    """

    RED = RED
    BLACK = BLACK

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = {RED: player1, BLACK: player2}
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.history = []  # dicts: fr, fc, tr, tc, moved, captured, turn, eval
        self.game_id = None
        self.finished = False
        self.winner_color = None
        self.operation_log = []

    # ---- rule API --------------------------------------------------------
    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (in_bounds(from_row, from_col) and in_bounds(to_row, to_col)):
            return False
        grid = self.board.grid
        return pattern_ok(grid, from_row, from_col, to_row, to_col) and \
            is_legal_after(grid, from_row, from_col, to_row, to_col)

    def _legal_moves_on(self, grid, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if pattern_ok(grid, fr, fc, tr, tc) and is_legal_after(grid, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def legal_moves(self, color=None):
        color = self.turn if color is None else color
        return self._legal_moves_on(self.board.grid, color)

    def is_in_check(self, color=None):
        color = self.turn if color is None else color
        return in_check(self.board.grid, color)

    # ---- evaluation and minimax (tips only) -----------------------------
    @staticmethod
    def evaluate(grid):
        """Static material evaluation from Red's perspective (positive favours Red)."""
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and ((piece.isupper() and r <= 4) or (piece.islower() and r >= 5)):
                    value += 100  # crossed the river
                score += value if piece.isupper() else -value
        return score

    def _minimax(self, grid, color, depth):
        if depth == 0:
            return self.evaluate(grid)
        moves = self._legal_moves_on(grid, color)
        if not moves:
            return -MATE_SCORE if color == RED else MATE_SCORE
        values = []
        for fr, fc, tr, tc in moves:
            child = apply_move_copy(grid, fr, fc, tr, tc)
            values.append(self._minimax(child, opposite(color), depth - 1))
        return max(values) if color == RED else min(values)

    def best_move(self, depth=2):
        """Minimax search for the side to move. Returns ((fr, fc, tr, tc), score) or None."""
        moves = self._legal_moves_on(self.board.grid, self.turn)
        best = None
        best_score = None
        for fr, fc, tr, tc in moves:
            child = apply_move_copy(self.board.grid, fr, fc, tr, tc)
            score = self._minimax(child, opposite(self.turn), depth - 1)
            if best_score is None or (score > best_score if self.turn == RED else score < best_score):
                best, best_score = (fr, fc, tr, tc), score
        if best is None:
            return None
        return best, best_score

    # ---- moves -----------------------------------------------------------
    def make_move(self, fr, fc, tr, tc):
        """Apply a legal move for the side to move. Returns (success, message)."""
        if self.finished:
            return False, "对局已结束，无法继续走子。"
        if not (in_bounds(fr, fc) and in_bounds(tr, tc)):
            return False, "坐标超出棋盘范围。"
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False, "起点没有棋子。"
        mover = color_of(piece)
        if mover != self.turn:
            return False, "这是对方的棋子，请选择己方棋子。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "走法不合规（棋子走法、蹩马腿/塞象眼、将帅照面或被将军等限制）。"

        captured = grid[tr][tc]
        self.board.place_piece(tr, tc, piece)
        self.board.place_piece(fr, fc, None)
        self.history.append({"fr": fr, "fc": fc, "tr": tr, "tc": tc, "moved": piece,
                             "captured": captured, "turn": mover,
                             "eval": self.evaluate(self.board.grid)})
        self.turn = opposite(mover)

        text = move_text(fr, fc, tr, tc)
        name = self.players[mover].name
        message = f"{name} 走棋 {text}"
        if captured is not None:
            message += f"，吃掉{PIECE_NAMES[captured]}"
        self._log(message)
        if in_check(self.board.grid, self.turn):
            message += "，将军！"

        if not self._legal_moves_on(self.board.grid, self.turn):
            if in_check(self.board.grid, self.turn):
                reason = "将死"
            else:
                reason = "困毙（无子可动）"
            self._finish(mover, f"{reason}，{name} 获胜。")
            message += f" {reason}，对局结束。"
        elif len(self.history) % FLUSH_INTERVAL == 0:
            self._save_moves()
        return True, message

    def undo(self):
        if self.finished or not self.history:
            return False, "没有可以撤销的走法。"
        last = self.history.pop()
        grid = self.board.grid
        grid[last["fr"]][last["fc"]] = last["moved"]
        grid[last["tr"]][last["tc"]] = last["captured"]
        self.turn = last["turn"]
        text = move_text(last["fr"], last["fc"], last["tr"], last["tc"])
        self._log(f"撤销走法 {text}")
        self._save_moves()
        return True, f"已撤销走法 {text}。"

    def forfeit(self, color=None):
        if self.finished:
            return False, "对局已结束。"
        loser = self.turn if color is None else color
        winner = opposite(loser)
        self._finish(winner, f"{self.players[loser].name} 认输，{self.players[winner].name} 获胜。")
        return True, f"{self.players[loser].name} 认输。"

    def tip(self):
        """Returns (move text, score) suggestion from minimax depth 2, or None."""
        result = self.best_move(depth=2)
        if result is None:
            return None
        (fr, fc, tr, tc), score = result
        return move_text(fr, fc, tr, tc), score

    # ---- persistence -----------------------------------------------------
    def _move_entries(self):
        return [(self.players[h["turn"]].player_id, move_text(h["fr"], h["fc"], h["tr"], h["tc"]))
                for h in self.history]

    def _sequence_text(self):
        return " ".join(text for _, text in self._move_entries())

    def _save_moves(self):
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_moves(self.game_id, self._move_entries())

    def _log(self, message):
        self.operation_log.append((time.time(), message))
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.add_log(self.game_id, message)

    def _finish(self, winner_color, reason):
        self.finished = True
        self.winner_color = winner_color
        self._log(reason)
        if self.db_manager is not None and self.game_id is not None:
            self.db_manager.save_moves(self.game_id, self._move_entries())
            winner = self.players[winner_color] if winner_color else None
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.history),
                self._sequence_text())

    def load_history(self, move_texts):
        """Rebuild the position from stored move texts. Raises ValueError on invalid data."""
        self.board = XiangqiBoard()
        self.history = []
        self.turn = RED
        self.finished = False
        self.winner_color = None
        for text in move_texts:
            parsed = parse_move_text(text)
            if parsed is None:
                raise ValueError(f"无效的历史走法记录: {text}")
            fr, fc, tr, tc = parsed
            grid = self.board.grid
            piece = grid[fr][fc]
            if piece is None or color_of(piece) != self.turn:
                raise ValueError(f"历史走法与棋局不一致: {text}")
            captured = grid[tr][tc]
            self.board.place_piece(tr, tc, piece)
            self.board.place_piece(fr, fc, None)
            self.history.append({"fr": fr, "fc": fc, "tr": tr, "tc": tc, "moved": piece,
                                 "captured": captured, "turn": self.turn,
                                 "eval": self.evaluate(self.board.grid)})
            self.turn = opposite(self.turn)
        if self.history and not self._legal_moves_on(self.board.grid, self.turn):
            self.finished = True
            self.winner_color = opposite(self.turn)

    def _restore(self, game_id):
        if self.db_manager is None:
            raise ValueError("缺少数据库连接，无法恢复对局。")
        row = self.db_manager.get_game(game_id)
        if row is None or row["game_type"] != "xiangqi":
            raise ValueError("未找到对应的象棋对局。")
        if row["status"] != "ongoing":
            raise ValueError("该对局已结束，无法恢复。")
        self.game_id = game_id
        self.load_history([text for _, _, text in self.db_manager.get_moves(game_id)])
        self._log("从保存记录恢复对局")

    # ---- interaction -----------------------------------------------------
    def _style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_board_style()

    def _handle_command(self, cmd):
        lower = cmd.lower()
        if not cmd:
            return True
        if lower in ("undo", "悔棋"):
            print(self.undo()[1])
            return True
        if lower in ("forfeit", "认输"):
            print(self.forfeit()[1])
            return True
        if lower in ("tip", "提示"):
            self._show_tip()
            return True
        if lower in ("save", "保存", "exit", "退出"):
            self._save_moves()
            print("对局已保存，可在主菜单选择'继续对战'恢复。")
            return False
        if lower in ("help", "帮助"):
            print("输入走法如 b2 e2（列 a-i，行 0-9）；命令: tip 提示 | undo 悔棋 | forfeit 认输 | save 保存退出")
            return True
        parsed = parse_move_text(cmd)
        if parsed is None:
            print("坐标格式错误，请使用如 'b2 e2' 的格式（列 a-i，行 0-9）。")
            return True
        print(self.make_move(*parsed)[1])
        return True

    def _show_tip(self):
        tip = self.tip()
        if tip is None:
            print("当前无可用走法。")
        else:
            text, score = tip
            print(f"提示（极小化极大，深度2）：建议走 {text}，局面评分 {score}（红方视角）")
        recent = self.history[-10:]
        if recent:
            trend = ", ".join(f"{i + 1}:{h['eval']}" for i, h in enumerate(recent))
            print(f"最近{len(recent)}步局面评估（红方视角）: {trend}")

    def play(self, game_id=None):
        """Start a new battle (game_id None) or resume a saved one. Returns the winning Player or None."""
        if game_id is None:
            if self.db_manager is not None:
                self.game_id = self.db_manager.create_game_record(
                    "xiangqi", self.player1.player_id, self.player2.player_id, time.time())
            self._log("对局开始")
        else:
            self._restore(game_id)
        print(f"\n象棋对局: 红方 {self.player1.name}（先手）  vs  黑方 {self.player2.name}")
        try:
            while not self.finished:
                print(self.board.render(self._style()))
                side = "红方" if self.turn == RED else "黑方"
                name = self.players[self.turn].name
                cmd = input(f"[{side} {name}] 请走棋（如 b2 e2）或输入 tip/undo/forfeit/save: ").strip()
                if not self._handle_command(cmd):
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n检测到异常退出，正在保存当前对局进度...")
            self._save_moves()
            raise
        if self.finished:
            print(self.board.render(self._style()))
            winner = self.players[self.winner_color] if self.winner_color else None
            print(f"对局结束: {winner.name + ' 获胜' if winner else '和棋'}")
        return self.players[self.winner_color] if self.winner_color else None
