"""Chinese Chess (xiangqi) battle module with rule engine and minimax tips."""

import re
import time

from utils.console import read_input

ROWS = 10
COLS = 9
RED = "R"
BLACK = "b"
PIECE_KINDS = "KAEHRCP"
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
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 45, "P": 10}
SOLDIER_RIVER_BONUS = 10
MINIMAX_DEPTH = 2
WIN_SCORE = 100000
INFINITY = 10 ** 9
TIP_WINDOW = 10
TIP_THRESHOLD = 50
PROGRESS_CACHE_INTERVAL = 5
COL_LETTERS = "abcdefghi"
MOVE_PATTERN = re.compile(r"([a-iA-I])(\d)[\s\-]*([a-iA-I])(\d)")
CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
SAVE_COMMANDS = ("save", "quit", "exit", "退出", "保存")
FORFEIT_COMMANDS = ("resign", "forfeit", "认输")
TIP_COMMANDS = ("tip", "提示")
LOG_COMMANDS = ("log", "日志")
HELP_COMMANDS = ("help", "帮助", "?")


def side_of(piece):
    """Return RED for uppercase pieces and BLACK for lowercase pieces."""
    return RED if piece.isupper() else BLACK


def opponent(side):
    return BLACK if side == RED else RED


def in_board(row, col):
    return 0 <= row < ROWS and 0 <= col < COLS


def in_palace(row, col, side):
    """Palace: rows 7-9 / cols 3-5 for red, rows 0-2 / cols 3-5 for black."""
    low, high = (7, 9) if side == RED else (0, 2)
    return low <= row <= high and 3 <= col <= 5


def crossed_river(row, side):
    """True if a piece of `side` located on `row` has crossed the Chu-Han border."""
    if side == RED:
        return row <= 4
    return row >= 5


def side_name(side):
    return "红方" if side == RED else "黑方"


class XiangqiBoard:
    """10x9 board. grid[row][col] holds a piece code or None.

    row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase codes are Black.
    """

    ROWS = ROWS
    COLS = COLS

    def __init__(self):
        self.grid = [[None] * COLS for _ in range(ROWS)]
        self.setup_initial_position()

    def setup_initial_position(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, ch in enumerate(line):
                self.grid[row][col] = None if ch == "." else ch

    def in_bounds(self, row, col):
        return in_board(row, col)

    def place_piece(self, row, col, piece):
        """Place a piece code; None clears the cell."""
        if not in_board(row, col):
            raise ValueError("坐标越界")
        if piece is None or piece == "":
            self.grid[row][col] = None
            return
        if not isinstance(piece, str) or len(piece) != 1 or piece.upper() not in PIECE_KINDS:
            raise ValueError(f"无效的棋子编码: {piece}")
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        if not in_board(row, col):
            return None
        return self.grid[row][col]

    def copy_grid(self):
        return [line[:] for line in self.grid]

    def render(self, style="standard"):
        width = CELL_WIDTH.get(style, CELL_WIDTH["standard"])
        lines = ["   " + "".join(COL_LETTERS[c].ljust(width) for c in range(COLS)).rstrip()]
        for row in range(ROWS):
            cells = "".join(
                (self.grid[row][col] or ".").ljust(width) for col in range(COLS)
            ).rstrip()
            lines.append(f"{row:>2} {cells}")
            if row == 4:
                lines.append("   ===== 楚 河 =====   ===== 汉 界 =====")
        return "\n".join(lines)


class XiangqiGame:
    """Interactive two-player Chinese Chess battle. player1 plays Red and moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.players = {RED: player1, BLACK: player2}
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.current_side = RED
        self.move_history = []   # dicts: move, side, captured, snapshot
        self.operation_log = []
        self.game_id = None
        self.start_time = None
        self.finished = False
        self.winner_side = None

    # ------------------------------------------------------------------
    # Notation helpers
    # ------------------------------------------------------------------
    def _parse_move(self, text):
        """Parse notation like 'b9a7' into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        match = MOVE_PATTERN.fullmatch(text.strip())
        if not match:
            return None
        from_col = ord(match.group(1).lower()) - ord("a")
        from_row = int(match.group(2))
        to_col = ord(match.group(3).lower()) - ord("a")
        to_row = int(match.group(4))
        return (from_row, from_col, to_row, to_col)

    @staticmethod
    def _move_text(move):
        fr, fc, tr, tc = move
        return f"{COL_LETTERS[fc]}{fr}{COL_LETTERS[tc]}{tr}"

    def _sequence_text(self):
        return " ".join(self._move_text(entry["move"]) for entry in self.move_history)

    # ------------------------------------------------------------------
    # Rule engine
    # ------------------------------------------------------------------
    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            low, high = sorted((fc, tc))
            for col in range(low + 1, high):
                if grid[fr][col] is not None:
                    count += 1
        elif fc == tc:
            low, high = sorted((fr, tr))
            for row in range(low + 1, high):
                if grid[row][fc] is not None:
                    count += 1
        return count

    def _can_move_piece(self, fr, fc, tr, tc):
        """Geometry, blocking and target rules for one piece (no check test)."""
        if not (in_board(fr, fc) and in_board(tr, tc)):
            return False
        if (fr, fc) == (tr, tc):
            return False
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        side = side_of(piece)
        target = grid[tr][tc]
        if target is not None and side_of(target) == side:
            return False

        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)
        kind = piece.upper()

        if kind == "K":
            return in_palace(tr, tc, side) and adr + adc == 1
        if kind == "A":
            return in_palace(tr, tc, side) and adr == 1 and adc == 1
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if crossed_river(tr, side):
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
        if kind in ("R", "C"):
            if fr != tr and fc != tc:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if kind == "R":
                return between == 0
            if target is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = (dr == -1 and dc == 0) if side == RED else (dr == 1 and dc == 0)
            if forward:
                return True
            return adr == 0 and adc == 1 and crossed_river(fr, side)
        return False

    def _find_king(self, side):
        king = "K" if side == RED else "k"
        for row in range(ROWS):
            for col in range(COLS):
                if self.board.grid[row][col] == king:
                    return (row, col)
        return None

    def _kings_face(self):
        """True if the two generals face each other with no piece between."""
        red_king = self._find_king(RED)
        black_king = self._find_king(BLACK)
        if red_king is None or black_king is None:
            return False
        if red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        for row in range(low + 1, high):
            if self.board.grid[row][col] is not None:
                return False
        return True

    def _is_square_attacked(self, row, col, by_side):
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) == by_side:
                    if self._can_move_piece(r, c, row, col):
                        return True
        return False

    def _in_check(self, side):
        king = self._find_king(side)
        if king is None:
            return False
        return self._is_square_attacked(king[0], king[1], opponent(side))

    def _is_legal_after(self, fr, fc, tr, tc):
        """Simulate the move and make sure the mover's general is not exposed."""
        grid = self.board.grid
        piece = grid[fr][fc]
        side = side_of(piece)
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._in_check(side) and not self._kings_face()
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = captured

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        """Full legality check: piece rules plus no self-check / no facing generals."""
        if not (in_board(from_row, from_col) and in_board(to_row, to_col)):
            return False
        if self.board.grid[from_row][from_col] is None:
            return False
        if not self._can_move_piece(from_row, from_col, to_row, to_col):
            return False
        return self._is_legal_after(from_row, from_col, to_row, to_col)

    def _generate_legal_moves(self, side):
        moves = []
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_move(self, side):
        grid = self.board.grid
        for fr in range(ROWS):
            for fc in range(COLS):
                piece = grid[fr][fc]
                if piece is None or side_of(piece) != side:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLS):
                        if self._is_valid_move(fr, fc, tr, tc):
                            return True
        return False

    # ------------------------------------------------------------------
    # Raw move helpers and minimax evaluation (tips only)
    # ------------------------------------------------------------------
    def _raw_move(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        piece = grid[fr][fc]
        captured = grid[tr][tc]
        grid[tr][tc] = piece
        grid[fr][fc] = None
        return piece, captured

    def _raw_undo(self, move, piece, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = piece
        grid[tr][tc] = captured

    def _evaluate(self):
        """Material evaluation from Red's point of view."""
        score = 0
        grid = self.board.grid
        for row in range(ROWS):
            for col in range(COLS):
                piece = grid[row][col]
                if piece is None:
                    continue
                side = side_of(piece)
                kind = piece.upper()
                value = PIECE_VALUES[kind]
                if kind == "P" and crossed_river(row, side):
                    value += SOLDIER_RIVER_BONUS
                score += value if side == RED else -value
        return score

    def _search(self, depth, alpha, beta, side):
        """Alpha-beta minimax; returns the score from Red's perspective."""
        if depth <= 0:
            return self._evaluate()
        moves = self._generate_legal_moves(side)
        if not moves:
            return -WIN_SCORE if side == RED else WIN_SCORE
        if side == RED:
            best = -INFINITY
            for move in moves:
                piece, captured = self._raw_move(move)
                try:
                    score = self._search(depth - 1, alpha, beta, BLACK)
                finally:
                    self._raw_undo(move, piece, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INFINITY
        for move in moves:
            piece, captured = self._raw_move(move)
            try:
                score = self._search(depth - 1, alpha, beta, RED)
            finally:
                self._raw_undo(move, piece, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def _best_move(self, side, depth=MINIMAX_DEPTH):
        moves = self._generate_legal_moves(side)
        if not moves:
            return None, (-WIN_SCORE if side == RED else WIN_SCORE)
        best_move = None
        best_score = -INFINITY if side == RED else INFINITY
        for move in moves:
            piece, captured = self._raw_move(move)
            try:
                score = self._search(depth - 1, -INFINITY, INFINITY, opponent(side))
            finally:
                self._raw_undo(move, piece, captured)
            if (side == RED and score > best_score) or (side == BLACK and score < best_score):
                best_score = score
                best_move = move
        return best_move, best_score

    def review_recent_moves(self, count=TIP_WINDOW):
        """Use minimax to comment on the last `count` moves. Returns a list of strings."""
        tips = []
        start = max(0, len(self.move_history) - count)
        live_grid = self.board.grid
        try:
            for index in range(start, len(self.move_history)):
                entry = self.move_history[index]
                move = entry["move"]
                side = entry["side"]
                self.board.grid = [line[:] for line in entry["snapshot"]]
                best_move, best_score = self._best_move(side, MINIMAX_DEPTH)
                piece, captured = self._raw_move(move)
                try:
                    played_score = self._search(MINIMAX_DEPTH - 1, -INFINITY, INFINITY,
                                                opponent(side))
                finally:
                    self._raw_undo(move, piece, captured)
                if best_move is None:
                    continue
                if side == RED:
                    loss = best_score - played_score
                else:
                    loss = played_score - best_score
                prefix = f"第{index + 1}手 {side_name(side)} {self._move_text(move)}"
                if loss <= TIP_THRESHOLD:
                    tips.append(f"{prefix}: 走法合理")
                else:
                    tips.append(f"{prefix}: 建议改为 {self._move_text(best_move)} "
                                f"(评估差约 {loss})")
        finally:
            self.board.grid = live_grid
        return tips

    # ------------------------------------------------------------------
    # Move execution and persistence
    # ------------------------------------------------------------------
    def _make_move(self, move):
        fr, fc, _, _ = move
        side = side_of(self.board.grid[fr][fc])
        snapshot = self.board.copy_grid()
        piece, captured = self._raw_move(move)
        self.move_history.append({
            "move": move,
            "side": side,
            "piece": piece,
            "captured": captured,
            "snapshot": snapshot,
        })
        self.current_side = opponent(side)
        self.operation_log.append(
            f"第{len(self.move_history)}手 {self.players[side].name} "
            f"{piece} {self._move_text(move)}" + (f" 吃 {captured}" if captured else "")
        )

    def _persist_progress(self):
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.update_game_progress(
                self.game_id, len(self.move_history), self._sequence_text())

    def _replay(self, moves):
        for token in moves:
            move = self._parse_move(token)
            if move is None:
                continue
            piece = self.board.grid[move[0]][move[1]]
            if piece is None or side_of(piece) != self.current_side:
                continue
            if self._is_valid_move(*move):
                self._make_move(move)

    def _finish(self, winner_side):
        self.finished = True
        self.winner_side = winner_side
        winner_id = None
        if winner_side is not None:
            winner_id = self.players[winner_side].player_id
        self.operation_log.append("对局结束")
        if self.game_id is not None and self.db_manager is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner_id,
                int(time.time()),
                len(self.move_history),
                self._sequence_text(),
            )

    # ------------------------------------------------------------------
    # Interactive loop
    # ------------------------------------------------------------------
    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def _print_help(self):
        print("命令说明:")
        print("  走法: 起点列行 + 终点列行，如 b9a7（列 a-i，行 0-9，行0为黑方底线）")
        print("  tip / 提示: 使用极小极大搜索点评最近10手")
        print("  resign / 认输: 认输并结束对局")
        print("  log / 日志: 查看操作日志")
        print("  save / 保存: 保存并返回主菜单")
        print("  help / 帮助: 显示本帮助")
        print("  说明: 无子可动的一方判负（困毙），将帅不能照面")

    def run(self, resume_moves=None, game_id=None):
        """Run the battle loop.

        resume_moves: optional recorded move tokens to replay.
        game_id: existing unfinished battle id to continue; None creates a new record.
        Returns True if the battle finished, False if it was suspended.
        """
        self.start_time = int(time.time())
        if game_id is None:
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
        else:
            self.game_id = game_id
        if resume_moves:
            self._replay(resume_moves)
            print(f"已恢复对局，共 {len(self.move_history)} 手。")

        print(f"\n中国象棋对局开始！红方 {self.player1.name} 先行，"
              f"黑方 {self.player2.name}。")
        print("输入走法（如 b9a7），输入 help 查看命令。")

        while True:
            print(self.board.render(self._display_style()))
            mover_side = self.current_side
            other_side = opponent(mover_side)
            print(f"轮到 {side_name(mover_side)}（{self.players[mover_side].name}）走子"
                  + ("，正在被将军！" if self._in_check(mover_side) else ""))
            try:
                text = read_input("> ")
            except EOFError:
                text = "save"
            command = text.strip().lower()

            if command in SAVE_COMMANDS:
                self._persist_progress()
                print("对局已保存，可在主菜单选择“继续对局”恢复。")
                return False
            if command in HELP_COMMANDS:
                self._print_help()
                continue
            if command in LOG_COMMANDS:
                for entry in self.operation_log or ["暂无操作记录。"]:
                    print(entry)
                continue
            if command in TIP_COMMANDS:
                print("正在分析最近的走法，请稍候……")
                for tip in self.review_recent_moves(TIP_WINDOW) or ["暂无可点评的走法。"]:
                    print(tip)
                continue
            if command in FORFEIT_COMMANDS:
                print(f"{side_name(mover_side)}认输，{side_name(other_side)}获胜！")
                self._finish(other_side)
                return True

            move = self._parse_move(text)
            if move is None:
                print("走法格式错误，请输入类似 b9a7 的走法。")
                continue
            fr, fc, tr, tc = move
            piece = self.board.grid[fr][fc]
            if piece is None:
                print("起点没有棋子。")
                continue
            if side_of(piece) != mover_side:
                print("这不是你的棋子。")
                continue
            if not self._is_valid_move(fr, fc, tr, tc):
                print("走法不合法（违反走子规则、被蹩腿/塞象眼、或导致己方被将军/将帅照面）。")
                continue

            self._make_move(move)
            if len(self.move_history) % PROGRESS_CACHE_INTERVAL == 0:
                self._persist_progress()

            if self._in_check(other_side):
                print("将军！")
            if not self._has_legal_move(other_side):
                print(f"{side_name(other_side)}无子可动（困毙），"
                      f"{side_name(mover_side)}获胜！")
                self._finish(mover_side)
                return True
