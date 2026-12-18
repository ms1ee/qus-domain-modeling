"""Chinese Chess (Xiangqi) battle module."""

import re
import time

ROWS, COLS = 10, 9
RED, BLACK = "red", "black"
COL_LETTERS = "abcdefghi"
INITIAL_LAYOUT = (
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
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
PIECE_VALUES = {"K": 0, "A": 2, "E": 2, "H": 4, "R": 9, "C": 4.5, "P": 1}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
MATE_SCORE = 100000
MAX_MOVES = 200
TIP_MIN_MOVES = 10
TIP_DEPTH = 2
SAVE_INTERVAL = 5
MOVE_PATTERN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def parse_move_text(text):
    """Parse 'b9e4' into (from_row, from_col, to_row, to_col); None if invalid."""
    if not isinstance(text, str):
        return None
    token = re.sub(r"\s+", "", text).lower()
    match = MOVE_PATTERN.match(token)
    if not match:
        return None
    from_col = COL_LETTERS.index(match.group(1))
    from_row = int(match.group(2))
    to_col = COL_LETTERS.index(match.group(3))
    to_row = int(match.group(4))
    return (from_row, from_col, to_row, to_col)


def move_to_text(from_row, from_col, to_row, to_col):
    return f"{COL_LETTERS[from_col]}{from_row}{COL_LETTERS[to_col]}{to_row}"


class XiangqiBoard:
    def __init__(self, setup=True):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if setup:
            self.setup_initial()

    def setup_initial(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, char in enumerate(line):
                self.grid[row][col] = None if char == "." else char

    def is_inside(self, row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.grid[row][col] == target:
                    return (row, col)
        return None

    def render(self, style="standard"):
        sep = STYLE_SEPARATORS.get(style, " ")
        compact = style == "compact"
        label_width = 0 if compact else 3
        lines = []
        if not compact:
            lines.append(" " * label_width + sep.join(COL_LETTERS.upper()))
        for row in range(ROWS):
            if row == 5:
                lines.append(" " * label_width + "————— 楚 河 ————— 汉 界 —————")
            cells = sep.join("+" if self.grid[row][col] is None else PIECE_NAMES[self.grid[row][col]]
                             for col in range(COLS))
            prefix = "" if compact else f"{row:>2} "
            lines.append(prefix + cells)
        return "\n".join(lines)


class XiangqiGame:
    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_color = RED
        self.move_history = []   # (fr, fc, tr, tc, captured)
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner = None
        self._unsaved_moves = 0
        self._undo_used = False

    # ----- rule helpers -----
    def _player_for(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _color_label(color):
        return "红方" if color == RED else "黑方"

    @staticmethod
    def _in_palace(row, col, color):
        if not 3 <= col <= 5:
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    def _between_count(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for col in range(fc + step, tc, step):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for row in range(fr + step, tr, step):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _pseudo_legal(self, fr, fc, tr, tc):
        """Movement-pattern check for the piece at (fr, fc), ignoring self-check."""
        grid = self.board.grid
        if not (self.board.is_inside(fr, fc) and self.board.is_inside(tr, tc)):
            return False
        piece = grid[fr][fc]
        if piece is None or (fr, fc) == (tr, tc):
            return False
        target = grid[tr][tc]
        color = color_of(piece)
        if target is not None and color_of(target) == color:
            return False
        kind = piece.upper()
        d_row = tr - fr
        d_col = tc - fc
        abs_row = abs(d_row)
        abs_col = abs(d_col)
        if kind == "K":
            return self._in_palace(tr, tc, color) and abs_row + abs_col == 1
        if kind == "A":
            return self._in_palace(tr, tc, color) and abs_row == 1 and abs_col == 1
        if kind == "E":
            if abs_row != 2 or abs_col != 2:
                return False
            if color == RED and tr < 5:
                return False
            if color == BLACK and tr > 4:
                return False
            return grid[fr + d_row // 2][fc + d_col // 2] is None
        if kind == "H":
            if abs_row == 2 and abs_col == 1:
                leg_row, leg_col = fr + d_row // 2, fc
            elif abs_row == 1 and abs_col == 2:
                leg_row, leg_col = fr, fc + d_col // 2
            else:
                return False
            return grid[leg_row][leg_col] is None
        if kind == "R":
            if d_row != 0 and d_col != 0:
                return False
            return self._between_count(fr, fc, tr, tc) == 0
        if kind == "C":
            if d_row != 0 and d_col != 0:
                return False
            between = self._between_count(fr, fc, tr, tc)
            return between == 0 if target is None else between == 1
        if kind == "P":
            forward = -1 if color == RED else 1
            crossed = fr <= 4 if color == RED else fr >= 5
            if d_row == forward and d_col == 0:
                return True
            if crossed and d_row == 0 and abs_col == 1:
                return True
            return False
        return False

    def _kings_facing(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        return all(self.board.grid[row][col] is None for row in range(low + 1, high))

    def _in_check(self, color):
        king = self.board.find_king(color)
        if king is None:
            return True
        if self._kings_facing():
            return True
        king_row, king_col = king
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is not None and color_of(piece) != color:
                    if self._pseudo_legal(row, col, king_row, king_col):
                        return True
        return False

    def _make(self, fr, fc, tr, tc):
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, fr, fc, tr, tc, captured):
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if self.finished:
            return False
        if not self._pseudo_legal(from_row, from_col, to_row, to_col):
            return False
        color = color_of(self.board.grid[from_row][from_col])
        captured = self._make(from_row, from_col, to_row, to_col)
        legal = not self._in_check(color)
        self._unmake(from_row, from_col, to_row, to_col, captured)
        return legal

    def _legal_moves(self, color):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if not self._pseudo_legal(fr, fc, tr, tc):
                            continue
                        captured = self._make(fr, fc, tr, tc)
                        legal = not self._in_check(color)
                        self._unmake(fr, fc, tr, tc, captured)
                        if legal:
                            moves.append((fr, fc, tr, tc))
        return moves

    # ----- evaluation and tips -----
    def evaluate(self, root):
        """Material evaluation from the perspective of colour `root`."""
        score = 0.0
        for row in range(ROWS):
            for col in range(COLS):
                piece = self.board.grid[row][col]
                if piece is None:
                    continue
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P":
                    crossed = row <= 4 if piece.isupper() else row >= 5
                    if crossed:
                        value += 1
                score += value if color_of(piece) == RED else -value
        return score if root == RED else -score

    def _minimax(self, depth, side, root, alpha, beta):
        if depth == 0:
            return self.evaluate(root)
        moves = self._legal_moves(side)
        if not moves:
            return -MATE_SCORE if side == root else MATE_SCORE
        if side == root:
            best = float("-inf")
            for fr, fc, tr, tc in moves:
                captured = self._make(fr, fc, tr, tc)
                score = self._minimax(depth - 1, opposite(side), root, alpha, beta)
                self._unmake(fr, fc, tr, tc, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = float("inf")
        for fr, fc, tr, tc in moves:
            captured = self._make(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opposite(side), root, alpha, beta)
            self._unmake(fr, fc, tr, tc, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def get_tip(self):
        """Minimax suggestion; only available once the game reaches the tip phase."""
        if self.finished or len(self.move_history) < TIP_MIN_MOVES:
            return None
        root = self.current_color
        best_move = None
        best_score = float("-inf")
        for fr, fc, tr, tc in self._legal_moves(root):
            captured = self._make(fr, fc, tr, tc)
            score = self._minimax(TIP_DEPTH - 1, opposite(root), root,
                                  float("-inf"), float("inf"))
            self._unmake(fr, fc, tr, tc, captured)
            if score > best_score:
                best_score = score
                best_move = (fr, fc, tr, tc)
        return best_move

    # ----- moves -----
    def apply_move(self, from_row, from_col, to_row, to_col):
        if not self._is_valid_move(from_row, from_col, to_row, to_col):
            raise ValueError("invalid move")
        piece = self.board.grid[from_row][from_col]
        color = color_of(piece)
        captured = self._make(from_row, from_col, to_row, to_col)
        self.move_history.append((from_row, from_col, to_row, to_col, captured))
        self._undo_used = False
        self._unsaved_moves += 1
        text = move_to_text(from_row, from_col, to_row, to_col)
        message = f"{self._color_label(color)} 走子 {text}"
        if captured:
            message += f"，吃掉{PIECE_NAMES[captured]}"
        messages = [message]
        self.operation_log.append(f"第{len(self.move_history)}手 {message}")
        opponent = opposite(color)
        if captured is not None and captured.upper() == "K":
            self._finish(color)
            return messages
        self.current_color = opponent
        if not self._legal_moves(opponent):
            if self._in_check(opponent):
                messages.append("将死！")
            else:
                messages.append("对方无子可动！")
            self._finish(color)
        elif len(self.move_history) >= MAX_MOVES:
            self._finish(None)
            messages.append("超过200回合，和棋。")
        elif self._in_check(opponent):
            messages.append("将军！")
        if not self.finished and self._unsaved_moves >= SAVE_INTERVAL:
            self.save_progress()
        return messages

    def undo_last_move(self):
        if self.finished or not self.move_history or self._undo_used:
            return False
        fr, fc, tr, tc, captured = self.move_history.pop()
        grid = self.board.grid
        piece = grid[tr][tc]
        grid[fr][fc] = piece
        grid[tr][tc] = captured
        self.current_color = color_of(piece)
        self._undo_used = True
        self.operation_log.append(f"撤销 {move_to_text(fr, fc, tr, tc)}")
        self.save_progress()
        return True

    def forfeit(self):
        loser = self.current_color
        self.operation_log.append(f"{self._color_label(loser)} 认输")
        self._finish(opposite(loser))

    def _finish(self, winner_color):
        self.finished = True
        self.winner = None if winner_color is None else self._player_for(winner_color)
        if self.game_id is not None:
            winner_id = self.winner.player_id if self.winner is not None else None
            self.db_manager.finish_game(self.game_id, winner_id, int(time.time()),
                                        len(self.move_history), self.move_sequence_text())
            self._unsaved_moves = 0

    def move_sequence_text(self):
        return " ".join(move_to_text(fr, fc, tr, tc)
                        for fr, fc, tr, tc, _ in self.move_history)

    def save_progress(self):
        if self.game_id is None:
            return
        self.db_manager.save_progress(self.game_id, len(self.move_history),
                                      self.move_sequence_text())
        self._unsaved_moves = 0

    def replay(self, move_text):
        for token in (move_text or "").split():
            move = parse_move_text(token)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"无效的历史步: {token}")
            self.apply_move(*move)
        self._unsaved_moves = 0

    # ----- session -----
    def _show_board(self, style):
        print(self.board.render(style))
        print(f"当前回合: {self._color_label(self.current_color)} "
              f"({self._player_for(self.current_color).name}) 已走 {len(self.move_history)} 手")

    def _handle_move_text(self, text):
        move = parse_move_text(text)
        if move is None:
            print("走法格式错误，请输入如 b9e4 的走法（列 a-i，行 0-9）。")
            return
        from_row, from_col, to_row, to_col = move
        piece = self.board.grid[from_row][from_col]
        if piece is None:
            print("起点没有棋子。")
            return
        if color_of(piece) != self.current_color:
            print("这不是你的棋子。")
            return
        if not self._is_valid_move(*move):
            if not self._pseudo_legal(*move):
                print("该棋子不能这样走。")
            else:
                print("此走法会导致己方将帅被攻击，不合法。")
            return
        for message in self.apply_move(*move):
            print(message)

    def _show_tip(self):
        if len(self.move_history) < TIP_MIN_MOVES:
            print(f"提示功能仅在对局已走 {TIP_MIN_MOVES} 手及以上时开放。")
            return
        move = self.get_tip()
        if move is None:
            print("当前没有可推荐的走法。")
        else:
            print(f"推荐走法（极小化极大搜索）: {move_to_text(*move)}")

    def _play_loop(self):
        style = self.config_manager.get_display_style()
        while not self.finished:
            self._show_board(style)
            try:
                text = input("请输入走法(如 b9e4)，或输入 tip/undo/forfeit/log/save: ").strip()
            except (EOFError, KeyboardInterrupt):
                self.save_progress()
                print("\n对局已暂存，可通过“继续对局”恢复。")
                return
            if not text:
                continue
            command = text.lower()
            if command == "undo":
                if self.undo_last_move():
                    print("已悔棋一步。")
                else:
                    print("当前无法悔棋（只能撤销上一手，且不能连续悔棋）。")
            elif command in ("forfeit", "resign"):
                loser = self.current_color
                self.forfeit()
                print(f"{self._color_label(opposite(loser))} 获胜（对方认输）。")
            elif command in ("save", "quit", "exit"):
                self.save_progress()
                print("对局已保存，返回主菜单。")
                return
            elif command == "log":
                print("\n".join(self.operation_log) or "暂无操作记录。")
            elif command == "tip":
                self._show_tip()
            else:
                self._handle_move_text(text)
        self._announce_result()

    def _announce_result(self):
        if self.winner is None:
            print("对局结束，和棋。")
        else:
            print(f"对局结束，{self.winner.name} 获胜！")

    def run(self, record=None):
        """Start a new battle, or resume one from a database record dict."""
        if record is None:
            self.start_time = int(time.time())
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        else:
            self.game_id = record["game_id"]
            self.start_time = record["start_time"]
            self.replay(record.get("move_sequence", ""))
        self.config_manager.set("unfinished_game_id", self.game_id)
        self._play_loop()
        if self.finished:
            self.config_manager.set("unfinished_game_id", None)
        return self.winner
