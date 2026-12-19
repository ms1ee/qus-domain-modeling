"""Chinese chess (xiangqi) battle module."""

import json
import re
import time

ROWS = 10
COLUMNS = 9
RED = "red"
BLACK = "black"
SNAPSHOT_INTERVAL = 5
INFINITY = 10 ** 9
FILE_LETTERS = "abcdefghi"
EMPTY_SYMBOL = "+"
_MOVE_PATTERN = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")

# Row 0 is Black's back rank (lowercase), row 9 is Red's back rank (uppercase).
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

RED_NAMES = {"K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵"}
BLACK_NAMES = {"k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒"}
PIECE_NAMES = {**RED_NAMES, **BLACK_NAMES}
PIECE_VALUES = {"k": 10000, "a": 20, "e": 20, "h": 40, "r": 90, "c": 45, "p": 10}
STYLE_WIDTH = {"compact": 1, "standard": 2, "expanded": 4}


def color_of(piece):
    return RED if piece.isupper() else BLACK


def opposite(color):
    return BLACK if color == RED else RED


def _in_bounds(row, col):
    return 0 <= row < ROWS and 0 <= col < COLUMNS


def _in_palace(row, col, color):
    if not 3 <= col <= 5:
        return False
    if color == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def _own_half(row, color):
    """True when ``row`` is on ``color``'s own side of the river."""
    if color == RED:
        return row >= 5
    return row <= 4


def _display_width(text):
    return sum(2 if ord(ch) >= 0x2E80 else 1 for ch in text)


def _pad(text, width):
    return text + " " * max(0, width - _display_width(text))


def _cell_text(piece, style):
    if piece is None:
        return EMPTY_SYMBOL
    if style == "compact":
        return piece
    return PIECE_NAMES[piece]


class XiangqiBoard:
    """9x10 xiangqi board. grid[row][col] is None or a piece code."""

    def __init__(self, empty=False):
        self.rows = ROWS
        self.columns = COLUMNS
        self.grid = [[None] * COLUMNS for _ in range(ROWS)]
        if not empty:
            self.setup_initial()

    def setup_initial(self):
        for row, line in enumerate(INITIAL_LAYOUT):
            for col, char in enumerate(line):
                self.grid[row][col] = None if char == "." else char

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def find_king(self, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLUMNS):
                if self.grid[row][col] == target:
                    return row, col
        return None

    def render(self, style="standard"):
        width = STYLE_WIDTH.get(style, STYLE_WIDTH["standard"])
        lines = ["   " + "".join(_pad(letter, width) for letter in FILE_LETTERS)]
        for row in range(ROWS):
            cells = "".join(_pad(_cell_text(self.grid[row][col], style), width)
                            for col in range(COLUMNS))
            lines.append(f"{row:>2} " + cells)
            if row == 4:
                lines.append("   " + _pad("楚 河", 4 * width) + _pad("汉 界", 4 * width))
        return "\n".join(lines)


class XiangqiGame:
    """Interactive two-player xiangqi game. Red (player1) moves first."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.game_id = None
        self.start_time = None
        self.turn = RED
        self.moves = []
        self.finished = False
        self.winner = None
        self.is_draw = False
        self.end_reason = ""

    # ------------------------------------------------------------------
    # players, notation and geometry
    # ------------------------------------------------------------------
    def player_of(self, color):
        return self.player1 if color == RED else self.player2

    @staticmethod
    def _parse_move(text):
        """Parse notation like 'b2e2' (file a-i, row 0-9) into (fr, fc, tr, tc)."""
        if not isinstance(text, str):
            return None
        match = _MOVE_PATTERN.match(text.strip())
        if not match:
            return None
        fc = FILE_LETTERS.index(match.group(1).lower())
        fr = int(match.group(2))
        tc = FILE_LETTERS.index(match.group(3).lower())
        tr = int(match.group(4))
        return fr, fc, tr, tc

    @staticmethod
    def _notation(fr, fc, tr, tc):
        return f"{FILE_LETTERS[fc]}{fr}{FILE_LETTERS[tc]}{tr}"

    @staticmethod
    def _count_between(grid, fr, fc, tr, tc):
        """Pieces strictly between two aligned squares; -1 if not aligned."""
        if fr == tr:
            low, high = sorted((fc, tc))
            return sum(1 for col in range(low + 1, high) if grid[fr][col] is not None)
        if fc == tc:
            low, high = sorted((fr, tr))
            return sum(1 for row in range(low + 1, high) if grid[row][fc] is not None)
        return -1

    def _reaches(self, grid, fr, fc, tr, tc):
        """Movement rule of the piece at (fr, fc) reaching (tr, tc), ignoring own-piece and check rules."""
        piece = grid[fr][fc]
        if piece is None or not _in_bounds(tr, tc) or (fr, fc) == (tr, tc):
            return False
        color = color_of(piece)
        kind = piece.lower()
        dr, dc = tr - fr, tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "k":
            return _in_palace(tr, tc, color) and adr + adc == 1
        if kind == "a":
            return _in_palace(tr, tc, color) and adr == 1 and adc == 1
        if kind == "e":
            if adr != 2 or adc != 2 or not _own_half(tr, color):
                return False
            return grid[fr + dr // 2][fc + dc // 2] is None
        if kind == "h":
            if (adr, adc) == (2, 1):
                leg = (fr + dr // 2, fc)
            elif (adr, adc) == (1, 2):
                leg = (fr, fc + dc // 2)
            else:
                return False
            return grid[leg[0]][leg[1]] is None
        if kind in ("r", "c"):
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(grid, fr, fc, tr, tc)
            if kind == "r":
                return between == 0
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "p":
            forward = -1 if color == RED else 1
            if dr == forward and dc == 0:
                return True
            return dr == 0 and adc == 1 and not _own_half(fr, color)
        return False

    def _kings_face(self, grid):
        red_king = None
        black_king = None
        for row in range(ROWS):
            for col in range(COLUMNS):
                if grid[row][col] == "K":
                    red_king = (row, col)
                elif grid[row][col] == "k":
                    black_king = (row, col)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        return self._count_between(grid, black_king[0], black_king[1],
                                   red_king[0], red_king[1]) == 0

    def _find_king(self, grid, color):
        target = "K" if color == RED else "k"
        for row in range(ROWS):
            for col in range(COLUMNS):
                if grid[row][col] == target:
                    return row, col
        return None

    def _in_check(self, grid, color):
        king = self._find_king(grid, color)
        if king is None:
            return True
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = grid[row][col]
                if piece is not None and color_of(piece) != color:
                    if self._reaches(grid, row, col, king[0], king[1]):
                        return True
        return self._kings_face(grid)

    def _is_legal_on(self, grid, color, fr, fc, tr, tc):
        """Full legality for ``color`` on the given grid (includes self-check and kings facing)."""
        if not (_in_bounds(fr, fc) and _in_bounds(tr, tc)):
            return False
        piece = grid[fr][fc]
        if piece is None or color_of(piece) != color:
            return False
        target = grid[tr][tc]
        if target is not None and color_of(target) == color:
            return False
        if not self._reaches(grid, fr, fc, tr, tc):
            return False
        grid[tr][tc] = piece
        grid[fr][fc] = None
        try:
            return not self._in_check(grid, color)
        finally:
            grid[fr][fc] = piece
            grid[tr][tc] = target

    def _is_valid_move(self, fr, fc, tr, tc):
        if self.finished:
            return False
        return self._is_legal_on(self.board.grid, self.turn, fr, fc, tr, tc)

    def _generate_moves(self, grid, color):
        moves = []
        for fr in range(ROWS):
            for fc in range(COLUMNS):
                piece = grid[fr][fc]
                if piece is None or color_of(piece) != color:
                    continue
                for tr in range(ROWS):
                    for tc in range(COLUMNS):
                        if self._is_legal_on(grid, color, fr, fc, tr, tc):
                            moves.append((fr, fc, tr, tc))
        return moves

    # ------------------------------------------------------------------
    # state changes
    # ------------------------------------------------------------------
    def start(self):
        if self.game_id is None:
            self.start_time = time.time()
            self.game_id = self.db_manager.create_game_record(
                "xiangqi", self.player1.player_id, self.player2.player_id, self.start_time)
            self.db_manager.add_operation_log(self.game_id, "start", "对局开始")

    def _apply(self, fr, fc, tr, tc):
        notation = self._notation(fr, fc, tr, tc)
        self.board.grid[tr][tc] = self.board.grid[fr][fc]
        self.board.grid[fr][fc] = None
        self.moves.append(notation)
        self.turn = opposite(self.turn)
        return notation

    def make_move(self, fr, fc, tr, tc):
        if self.finished:
            return False, "对局已经结束。"
        if not self._is_valid_move(fr, fc, tr, tc):
            return False, "非法走法：请检查棋子是否属于当前行棋方、走法是否符合规则，" \
                          "以及是否会导致己方被将军或将帅照面。"
        self.start()
        mover = self.turn
        mover_player = self.player_of(mover)
        notation = self._apply(fr, fc, tr, tc)
        message = f"{mover_player.name} 走子 {notation}。"
        next_color = self.turn
        if not self._generate_moves(self.board.grid, next_color):
            next_player = self.player_of(next_color)
            self._finish(mover_player, "win",
                         f"{next_player.name} 无子可动（困毙），{mover_player.name} 获胜")
            return True, message + " 对方无子可动，己方获胜！"
        if self._in_check(self.board.grid, next_color):
            message += " 将军！"
        if len(self.moves) % SNAPSHOT_INTERVAL == 0:
            self._save_snapshot()
        else:
            self._update_progress()
        return True, message

    def forfeit(self, player=None):
        if self.finished:
            return False, "对局已结束。"
        self.start()
        loser = player or self.player_of(self.turn)
        winner = self.player2 if loser.player_id == self.player1.player_id else self.player1
        self._finish(winner, "forfeit", f"{loser.name} 认输，{winner.name} 获胜")
        return True, f"{loser.name} 认输，{winner.name} 获胜。"

    def _finish(self, winner, result, reason):
        self.finished = True
        self.winner = winner
        self.is_draw = winner is None
        self.end_reason = reason
        if self.game_id is not None:
            self.db_manager.add_operation_log(self.game_id, result, reason)
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner else None,
                time.time(),
                len(self.moves),
                " ".join(self.moves),
            )

    def _update_progress(self):
        if self.game_id is not None:
            self.db_manager.update_battle_progress(self.game_id, len(self.moves), " ".join(self.moves))

    def _save_snapshot(self):
        if self.game_id is None:
            return
        state = json.dumps({"moves": self.moves}, ensure_ascii=False)
        self.db_manager.save_recovery_snapshot(self.game_id, len(self.moves), state)
        self._update_progress()

    def pause(self):
        if self.finished or self.game_id is None:
            return
        self._save_snapshot()
        self.db_manager.add_operation_log(self.game_id, "pause", "暂存对局并退出")

    def resume(self, battle_id, start_time, state_data):
        """Rebuild the game by replaying the recorded moves from the initial layout."""
        self.game_id = battle_id
        self.start_time = start_time
        data = json.loads(state_data) if state_data else {}
        self.board = XiangqiBoard()
        self.moves = []
        self.turn = RED
        for notation in data.get("moves", []):
            move = self._parse_move(notation)
            if move is None or not self._is_valid_move(*move):
                raise ValueError(f"恢复失败：无效的历史走法 {notation}")
            self._apply(*move)
        self.db_manager.add_operation_log(battle_id, "resume", "从暂存/异常状态恢复对局")

    # ------------------------------------------------------------------
    # minimax evaluation (used only for tips)
    # ------------------------------------------------------------------
    def _evaluate(self, grid):
        """Material score from Red's perspective, with a bonus for soldiers across the river."""
        score = 0
        for row in range(ROWS):
            for col in range(COLUMNS):
                piece = grid[row][col]
                if piece is None:
                    continue
                color = color_of(piece)
                kind = piece.lower()
                value = PIECE_VALUES[kind]
                if kind == "p" and not _own_half(row, color):
                    value += 10
                score += value if color == RED else -value
        return score

    def _search(self, grid, depth, color, alpha, beta):
        """Alpha-beta minimax; returns the score from Red's perspective."""
        if depth == 0:
            return self._evaluate(grid)
        moves = self._generate_moves(grid, color)
        if not moves:
            return -INFINITY if color == RED else INFINITY
        if color == RED:
            best = -INFINITY
            for fr, fc, tr, tc in moves:
                piece = grid[fr][fc]
                captured = grid[tr][tc]
                grid[tr][tc] = piece
                grid[fr][fc] = None
                try:
                    score = self._search(grid, depth - 1, BLACK, alpha, beta)
                finally:
                    grid[fr][fc] = piece
                    grid[tr][tc] = captured
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INFINITY
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = self._search(grid, depth - 1, RED, alpha, beta)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def get_tip(self, depth=2):
        """Suggest a move with minimax search. Only used as a hint, never as an AI player."""
        if self.finished:
            return "对局已结束，无提示。"
        grid = [row[:] for row in self.board.grid]
        moves = self._generate_moves(grid, self.turn)
        if not moves:
            return "当前无可行走法。"
        best_move = None
        best_score = None
        for fr, fc, tr, tc in moves:
            piece = grid[fr][fc]
            captured = grid[tr][tc]
            grid[tr][tc] = piece
            grid[fr][fc] = None
            try:
                score = self._search(grid, depth - 1, opposite(self.turn), -INFINITY, INFINITY)
            finally:
                grid[fr][fc] = piece
                grid[tr][tc] = captured
            if best_score is None or (self.turn == RED and score > best_score) \
                    or (self.turn == BLACK and score < best_score):
                best_move, best_score = (fr, fc, tr, tc), score
        return (f"提示（极小极大搜索，深度{depth}）：建议走法 {self._notation(*best_move)}，"
                f"局面评估 {best_score}（红方视角，正值对红方有利）")

    # ------------------------------------------------------------------
    # presentation and interaction
    # ------------------------------------------------------------------
    def _display_style(self):
        if self.config_manager is None:
            return "standard"
        return self.config_manager.get_display_style()

    def render_board(self):
        return self.board.render(self._display_style())

    def _turn_name(self):
        return "红方" if self.turn == RED else "黑方"

    def run(self):
        """Interactive loop. Returns 'finished' or 'paused'."""
        self.start()
        print("中国象棋对局开始！红方先手。")
        print("输入走法如 b2e2（列a-i，行0-9，0为黑方底线）；h 提示；f 认输；s 暂存并退出。")
        while not self.finished:
            print(self.render_board())
            player = self.player_of(self.turn)
            print(f"当前回合：{player.name}（{self._turn_name()}）  已走 {len(self.moves)} 步")
            try:
                text = input(f"[{player.name}] 请输入走法: ").strip()
            except EOFError:
                self.pause()
                return "paused"
            lowered = text.lower()
            if lowered in ("s", "save", "q"):
                self.pause()
                print("对局已暂存，可通过【继续对局】恢复。")
                return "paused"
            if lowered in ("h", "hint", "tip"):
                print(self.get_tip())
                continue
            if lowered in ("f", "forfeit", "resign"):
                confirm = input("确认认输？(y/n): ").strip().lower()
                if confirm == "y":
                    _, message = self.forfeit()
                    print(message)
                continue
            move = self._parse_move(text)
            if move is None:
                print("走法格式错误，请输入如 b2e2 的格式（列a-i，行0-9）。")
                continue
            _, message = self.make_move(*move)
            print(message)
        print(self.render_board())
        print(f"对局结束：{self.end_reason}")
        return "finished"
