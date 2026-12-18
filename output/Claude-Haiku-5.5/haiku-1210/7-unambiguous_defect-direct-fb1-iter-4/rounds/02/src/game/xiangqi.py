"""Chinese chess (xiangqi) battle module with rule engine and minimax tips."""

import re
import time

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COL_LETTERS = "ABCDEFGHI"
MAX_MOVES = 300
FLUSH_INTERVAL = 5
INF = 10 ** 9
ORTHO = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_MOVES = (
    # (dr, dc, leg_dr, leg_dc)
    (-2, -1, -1, 0), (-2, 1, -1, 0), (2, -1, 1, 0), (2, 1, 1, 0),
    (-1, -2, 0, -1), (1, -2, 0, -1), (-1, 2, 0, 1), (1, 2, 0, 1),
)
ELEPHANT_MOVES = ((2, 2), (2, -2), (-2, 2), (-2, -2))
PIECE_VALUES = {"K": 10000, "A": 200, "E": 200, "H": 420, "R": 900, "C": 450, "P": 100}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
STYLE_SEPARATORS = {"compact": "", "standard": " ", "expanded": "  "}
INITIAL_LAYOUT = {
    0: "rheakaehr",
    2: ".c.....c.",
    3: "p.p.p.p.p",
    6: "P.P.P.P.P",
    7: ".C.....C.",
    9: "RHEAKAEHR",
}
MOVE_PATTERN = re.compile(r"\s*([A-Ia-i])\s*(\d)\s*[-\s>]*\s*([A-Ia-i])\s*(\d)\s*")
RESULT_TEXT = {"win": "胜利", "forfeit": "认输", "stalemate": "无子可动", "king": "吃将"}

HELP_TEXT = (
    "走法格式：起点+终点，例如 B2-B4（列A-I，行0-9，行0为黑方底线，行9为红方底线）。\n"
    "命令：悔棋（仅可撤销上一步）、认输、提示（极小极大搜索推荐走法）、"
    "复盘（查看最近10手局面评估）、退出（保存并返回）、帮助"
)


def color_of(piece):
    if piece is None:
        return None
    return RED if piece.isupper() else BLACK


def opponent_of(color):
    return BLACK if color == RED else RED


class XiangqiBoard:
    """10x9 board. grid[row][col]; row 0 is Black's back rank, row 9 is Red's."""

    def __init__(self, empty=False):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        for row, layout in INITIAL_LAYOUT.items():
            for col, ch in enumerate(layout):
                self.grid[row][col] = None if ch == "." else ch

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    @staticmethod
    def in_bounds(row, col):
        return 0 <= row < ROWS and 0 <= col < COLS

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for r in range(ROWS):
            for c in range(COLS):
                if self.grid[r][c] == target:
                    return (r, c)
        return None


class XiangqiGame:
    """Two-player xiangqi match. Red (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db = db_manager
        self.config = config_manager
        self.board = XiangqiBoard()
        self.turn = RED
        self.history = []          # (fr, fc, tr, tc, moved_piece, captured)
        self.move_texts = []
        self.eval_history = []     # static evaluation (red perspective) after each move
        self.game_id = None
        self.finished = False
        self.winner = None
        self.result_type = None
        self.can_undo = False
        self.operation_log = []
        self.start_time = None

    # ----- players -----
    def player_of(self, color):
        return self.player1 if color == RED else self.player2

    def current_player(self):
        return self.player_of(self.turn)

    # ----- lifecycle -----
    def start(self, game_id=None):
        if game_id is None:
            self.start_time = int(time.time())
            self.game_id = self.db.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time
            )
            self._log("开始对局")
            return self.game_id

        record = self.db.get_game(game_id)
        if record is None:
            raise ValueError(f"对局 {game_id} 不存在")
        if record["game_type"] != "xiangqi":
            raise ValueError("该对局不是中国象棋")
        self.game_id = game_id
        self.start_time = record["start_time"]
        for text in self.db.get_moves(game_id):
            move = self._parse_move(text)
            if move is None or not self.make_move(*move):
                break
        self.can_undo = False
        self._log("恢复对局")
        return game_id

    def _format_move(self, fr, fc, tr, tc):
        return f"{COL_LETTERS[fc]}{fr}-{COL_LETTERS[tc]}{tr}"

    def _parse_move(self, text):
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text)
        if not match:
            return None
        fc = COL_LETTERS.index(match.group(1).upper())
        fr = int(match.group(2))
        tc = COL_LETTERS.index(match.group(3).upper())
        tr = int(match.group(4))
        return (fr, fc, tr, tc)

    def _log(self, action):
        self.operation_log.append(f"{time.strftime('%H:%M:%S')} {action}")
        if self.game_id is not None:
            self.db.add_operation_log(self.game_id, action)

    def _flush(self):
        if self.game_id is not None:
            self.db.save_moves(self.game_id, list(self.move_texts))

    def save_progress(self):
        if self.game_id is not None and not self.finished:
            self._flush()
            self._log("保存并退出")

    def _finish(self, winner, result_type):
        self.finished = True
        self.winner = winner
        self.result_type = result_type
        if self.game_id is not None:
            self.db.save_moves(self.game_id, list(self.move_texts))
            self.db.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                int(time.time()),
                len(self.move_texts),
                " ".join(self.move_texts),
                result_type,
            )
            self._log(f"对局结束({result_type})")

    def forfeit(self):
        winner = self.player_of(opponent_of(self.turn))
        self._log(f"{self.current_player().name} 认输")
        self._finish(winner, "forfeit")
        return winner

    def undo_last_move(self):
        if not self.can_undo or not self.history or self.finished:
            return False
        fr, fc, tr, tc, piece, captured = self.history.pop()
        self._revert(fr, fc, tr, tc, piece, captured)
        self.turn = color_of(piece)
        self.move_texts.pop()
        self.eval_history.pop()
        self.can_undo = False
        self._flush()
        self._log(f"悔棋 {self._format_move(fr, fc, tr, tc)}")
        return True

    # ----- geometry and rules -----
    @staticmethod
    def _in_palace(color, row, col):
        if not (3 <= col <= 5):
            return False
        if color == RED:
            return 7 <= row <= 9
        return 0 <= row <= 2

    @staticmethod
    def _crossed_river(color, row):
        return row <= 4 if color == RED else row >= 5

    def _can_land(self, color, row, col):
        if not self.board.in_bounds(row, col):
            return False
        target = self.board.get_piece(row, col)
        return target is None or color_of(target) != color

    def _pseudo_moves(self, row, col):
        """Pseudo-legal destinations for the piece at (row, col) (ignores check)."""
        piece = self.board.get_piece(row, col)
        if piece is None:
            return []
        color = color_of(piece)
        kind = piece.upper()
        grid = self.board.grid
        targets = []

        if kind == "K":
            for dr, dc in ORTHO:
                nr, nc = row + dr, col + dc
                if self._in_palace(color, nr, nc) and self._can_land(color, nr, nc):
                    targets.append((nr, nc))
        elif kind == "A":
            for dr, dc in DIAG:
                nr, nc = row + dr, col + dc
                if self._in_palace(color, nr, nc) and self._can_land(color, nr, nc):
                    targets.append((nr, nc))
        elif kind == "E":
            for dr, dc in ELEPHANT_MOVES:
                nr, nc = row + dr, col + dc
                eye_r, eye_c = row + dr // 2, col + dc // 2
                if not self.board.in_bounds(nr, nc):
                    continue
                if grid[eye_r][eye_c] is not None:
                    continue
                if color == RED and nr < 5:
                    continue
                if color == BLACK and nr > 4:
                    continue
                if self._can_land(color, nr, nc):
                    targets.append((nr, nc))
        elif kind == "H":
            for dr, dc, ldr, ldc in HORSE_MOVES:
                leg_r, leg_c = row + ldr, col + ldc
                nr, nc = row + dr, col + dc
                if not self.board.in_bounds(leg_r, leg_c) or grid[leg_r][leg_c] is not None:
                    continue
                if self._can_land(color, nr, nc):
                    targets.append((nr, nc))
        elif kind == "R":
            for dr, dc in ORTHO:
                nr, nc = row + dr, col + dc
                while self.board.in_bounds(nr, nc):
                    target = grid[nr][nc]
                    if target is None:
                        targets.append((nr, nc))
                    else:
                        if color_of(target) != color:
                            targets.append((nr, nc))
                        break
                    nr += dr
                    nc += dc
        elif kind == "C":
            for dr, dc in ORTHO:
                nr, nc = row + dr, col + dc
                screen_found = False
                while self.board.in_bounds(nr, nc):
                    target = grid[nr][nc]
                    if not screen_found:
                        if target is None:
                            targets.append((nr, nc))
                        else:
                            screen_found = True
                    elif target is not None:
                        if color_of(target) != color:
                            targets.append((nr, nc))
                        break
                    nr += dr
                    nc += dc
        elif kind == "P":
            forward = -1 if color == RED else 1
            nr, nc = row + forward, col
            if self._can_land(color, nr, nc):
                targets.append((nr, nc))
            if self._crossed_river(color, row):
                for dc in (-1, 1):
                    nr, nc = row, col + dc
                    if self._can_land(color, nr, nc):
                        targets.append((nr, nc))
        return targets

    def kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        lo, hi = sorted((red_king[0], black_king[0]))
        for r in range(lo + 1, hi):
            if self.board.grid[r][col] is not None:
                return False
        return True

    def is_in_check(self, color):
        """True if the king of `color` is attacked. A side without a king is not in check."""
        king = self.board.find_king(color)
        if king is None:
            return False
        attacker = opponent_of(color)
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is not None and color_of(piece) == attacker:
                    if king in self._pseudo_moves(r, c):
                        return True
        return False

    def _apply(self, fr, fc, tr, tc):
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _revert(self, fr, fc, tr, tc, piece, captured):
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _is_legal_move(self, fr, fc, tr, tc):
        piece = self.board.get_piece(fr, fc)
        color = color_of(piece)
        moved, captured = self._apply(fr, fc, tr, tc)
        legal = not self.kings_face() and not self.is_in_check(color)
        self._revert(fr, fc, tr, tc, moved, captured)
        return legal

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.in_bounds(from_row, from_col) and self.board.in_bounds(to_row, to_col)):
            return False
        if self.board.get_piece(from_row, from_col) is None:
            return False
        if (to_row, to_col) not in self._pseudo_moves(from_row, from_col):
            return False
        return self._is_legal_move(from_row, from_col, to_row, to_col)

    def legal_moves(self, color):
        moves = []
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None or color_of(piece) != color:
                    continue
                for tr, tc in self._pseudo_moves(r, c):
                    if self._is_legal_move(r, c, tr, tc):
                        moves.append((r, c, tr, tc))
        return moves

    def make_move(self, fr, fc, tr, tc):
        """Apply a legal move for the side to move. Returns True on success."""
        if self.finished or not self._is_valid_move(fr, fc, tr, tc):
            return False
        mover = color_of(self.board.get_piece(fr, fc))
        if mover != self.turn:
            return False
        moved, captured = self._apply(fr, fc, tr, tc)
        self.history.append((fr, fc, tr, tc, moved, captured))
        self.move_texts.append(self._format_move(fr, fc, tr, tc))
        self.turn = opponent_of(mover)
        self.eval_history.append(self.evaluate(RED))
        self.can_undo = True
        self._after_move(mover, captured)
        return True

    def _after_move(self, mover, captured):
        if captured is not None and captured.upper() == "K":
            self._finish(self.player_of(mover), "king")
            return
        if not self.legal_moves(self.turn):
            self._finish(self.player_of(mover), "stalemate")
            return
        if len(self.move_texts) >= MAX_MOVES:
            self._finish(None, "draw")

    # ----- evaluation and minimax -----
    def evaluate(self, perspective=RED):
        score = 0
        for r in range(ROWS):
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                if piece is None:
                    continue
                color = color_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and self._crossed_river(color, r):
                    value += 60
                value += (4 - abs(c - 4)) * 3
                score += value if color == RED else -value
        return score if perspective == RED else -score

    def _minimax(self, depth, side, root_color):
        if depth == 0:
            return self.evaluate(root_color)
        moves = self.legal_moves(side)
        if not moves:
            return -INF // 2 if side == root_color else INF // 2
        if side == root_color:
            best = -INF
            for fr, fc, tr, tc in moves:
                moved, captured = self._apply(fr, fc, tr, tc)
                best = max(best, self._minimax(depth - 1, opponent_of(side), root_color))
                self._revert(fr, fc, tr, tc, moved, captured)
        else:
            best = INF
            for fr, fc, tr, tc in moves:
                moved, captured = self._apply(fr, fc, tr, tc)
                best = min(best, self._minimax(depth - 1, opponent_of(side), root_color))
                self._revert(fr, fc, tr, tc, moved, captured)
        return best

    def best_move(self, depth=2):
        """Minimax recommendation for the side to move. Returns (move, score)."""
        color = self.turn
        best, best_score = None, -INF
        for fr, fc, tr, tc in self.legal_moves(color):
            moved, captured = self._apply(fr, fc, tr, tc)
            score = self._minimax(depth - 1, opponent_of(color), color)
            self._revert(fr, fc, tr, tc, moved, captured)
            if score > best_score:
                best, best_score = (fr, fc, tr, tc), score
        return best, best_score

    def review_last_moves(self, count=10):
        """Static evaluation changes for the most recent moves (red perspective)."""
        lines = []
        start = max(0, len(self.move_texts) - count)
        for i in range(start, len(self.move_texts)):
            prev = self.eval_history[i - 1] if i > 0 else 0
            now = self.eval_history[i]
            lines.append(f"第{i + 1}手 {self.move_texts[i]}  局面评估 {now:+d} (变化 {now - prev:+d})")
        return lines

    # ----- display -----
    def render_board(self):
        style = self.config.get("board_style", "standard") if self.config else "standard"
        sep = STYLE_SEPARATORS.get(style, " ")
        lines = ["   " + sep.join(COL_LETTERS)]
        for r in range(ROWS):
            cells = []
            for c in range(COLS):
                piece = self.board.get_piece(r, c)
                cells.append("+" if piece is None else PIECE_NAMES[piece])
            lines.append(f"{r:>2} " + sep.join(cells))
            if r == 4:
                lines.append("   ~~~~ 楚 河 ~~~~      ~~~~ 汉 界 ~~~~")
        return "\n".join(lines)

    def _print_board(self):
        print(self.render_board())

    # ----- main loop -----
    def play(self):
        """Run the interactive match. Returns the winning Player, or None."""
        if self.game_id is None:
            self.start()
        print(f"中国象棋对局：{self.player1.name}(红) 对 {self.player2.name}(黑)")
        while not self.finished:
            self._print_board()
            color = self.turn
            player = self.player_of(color)
            if self.is_in_check(color):
                print("当前处于被将军状态！")
            try:
                raw = input(f"轮到 {player.name} ({'红' if color == RED else '黑'})，"
                            f"请输入走法 (如 B2-B4) 或命令 (悔棋/认输/提示/复盘/退出/帮助): ")
            except EOFError:
                self.save_progress()
                return None
            text = raw.strip()
            if not text:
                print("输入不能为空。")
                continue
            if text in ("悔棋", "undo"):
                if self.undo_last_move():
                    print("已悔棋（撤销上一步）。")
                else:
                    print("当前无法悔棋：只能撤销刚刚走的一步。")
                continue
            if text in ("认输", "forfeit"):
                self.forfeit()
                break
            if text in ("退出", "exit"):
                self.save_progress()
                print("对局已保存，可在『继续对局』中恢复。")
                return None
            if text in ("提示", "tip"):
                move, score = self.best_move(depth=2)
                if move is None:
                    print("无合法走法。")
                else:
                    print(f"推荐走法: {self._format_move(*move)} (搜索评估 {score:+d})")
                continue
            if text in ("复盘", "review"):
                lines = self.review_last_moves(10)
                print("\n".join(lines) if lines else "暂无走法记录。")
                continue
            if text in ("帮助", "help"):
                print(HELP_TEXT)
                continue

            move = self._parse_move(text)
            if move is None:
                print("走法格式错误，示例：B2-B4 或 B2 B4。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.get_piece(fr, fc)
            if piece is None:
                print("起点没有棋子。")
                continue
            if color_of(piece) != color:
                print("这不是你的棋子（当前轮到另一方）。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法（不符合棋子走法、未解除被将军或导致王见面）。")
                continue
            self.make_move(fr, fc, tr, tc)
            self._log(f"{player.name} 走子 {self._format_move(fr, fc, tr, tc)}")
            if len(self.move_texts) % FLUSH_INTERVAL == 0:
                self._flush()
            if self.finished:
                break
            if self.is_in_check(self.turn):
                print("将军！")

        if self.finished:
            self._print_board()
            if self.winner is not None:
                print(f"对局结束，胜者：{self.winner.name}（{RESULT_TEXT.get(self.result_type, '')}）")
            else:
                print("对局结束，和棋。")
        return self.winner
