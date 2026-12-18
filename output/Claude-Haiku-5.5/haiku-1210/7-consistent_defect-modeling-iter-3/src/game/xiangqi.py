"""Chinese Chess (Xiangqi) battle module."""

import re

from game.base import BattleRecorder, current_display_style

ROWS = 10
COLS = 9
RED = "red"
BLACK = "black"
COLUMN_LABELS = "ABCDEFGHI"
INF = 10 ** 9
MATE_SCORE = 100000
PIECE_VALUES = {"K": 10000, "A": 20, "E": 20, "H": 40, "R": 90, "C": 50, "P": 10}
PIECE_NAMES = {
    "K": "帅", "A": "仕", "E": "相", "H": "马", "R": "车", "C": "炮", "P": "兵",
    "k": "将", "a": "士", "e": "象", "h": "马", "r": "车", "c": "炮", "p": "卒",
}
BACK_RANK = "rheakaehr"
SAVE_COMMANDS = ("save", "quit", "exit", "q", "保存退出")
UNDO_COMMANDS = ("undo", "u", "悔棋")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
HELP_COMMANDS = ("help", "h", "?", "帮助")
TIP_COMMANDS = ("tip", "t", "提示")
BOARD_COMMANDS = ("board", "show")


def side_of(piece):
    return RED if piece.isupper() else BLACK


def opponent(side):
    return BLACK if side == RED else RED


def in_palace(row, col, side):
    if not (3 <= col <= 5):
        return False
    if side == RED:
        return 7 <= row <= 9
    return 0 <= row <= 2


def crossed_river(row, side):
    return row <= 4 if side == RED else row >= 5


def initial_layout():
    grid = [[None] * COLS for _ in range(ROWS)]
    for col, code in enumerate(BACK_RANK):
        grid[0][col] = code
        grid[9][col] = code.upper()
    grid[2][1] = grid[2][7] = "c"
    grid[7][1] = grid[7][7] = "C"
    for col in (0, 2, 4, 6, 8):
        grid[3][col] = "p"
        grid[6][col] = "P"
    return grid


class XiangqiBoard:
    """9x10 board. grid[row][col] is a piece code or None.

    Row 0 is Black's back rank, row 9 is Red's back rank.
    Uppercase codes are Red, lowercase codes are Black.
    """

    def __init__(self):
        self.rows = ROWS
        self.columns = COLS
        self.grid = initial_layout()

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.rows and 0 <= col < self.columns

    def find_king(self, side):
        target = "K" if side == RED else "k"
        for r in range(self.rows):
            for c in range(self.columns):
                if self.grid[r][c] == target:
                    return r, c
        return None

    def render(self, style="standard"):
        compact = style == "compact"
        lines = []
        if not compact:
            lines.append("   " + "".join(f"{label}  " for label in COLUMN_LABELS))
        for r in range(self.rows):
            cells = []
            for c in range(self.columns):
                piece = self.grid[r][c]
                cells.append(PIECE_NAMES[piece] + " " if piece else "+  ")
            prefix = "" if compact else f"{r:>2} "
            lines.append(prefix + "".join(cells).rstrip())
            if r == 4:
                lines.append(("" if compact else "   ") + "  楚 河        汉 界")
            elif style == "expanded" and r < self.rows - 1:
                lines.append("")
        return "\n".join(lines)


class XiangqiGame:
    """Runs one xiangqi battle. player1 plays Red (moves first), player2 plays Black."""

    def __init__(self, player1, player2, db_manager, config_manager):
        self.player1 = player1
        self.player2 = player2
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = XiangqiBoard()
        self.recorder = BattleRecorder(db_manager, "xiangqi", player1, player2)
        self.history = []
        self.winner = None
        self.finished = False
        self.can_undo = False
        self.result_text = ""

    @classmethod
    def resume(cls, player1, player2, db_manager, config_manager, game_id, start_time, moves):
        game = cls(player1, player2, db_manager, config_manager)
        game.recorder.attach(game_id, start_time, moves)
        for move in moves:
            parsed = game._parse_move(move["notation"])
            if parsed is None:
                raise ValueError(f"corrupt move record: {move['notation']}")
            game._apply(*parsed)
        game.can_undo = bool(game.history)
        return game

    # ----- notation -----
    @staticmethod
    def _format_move(fr, fc, tr, tc):
        return f"{COLUMN_LABELS[fc]}{fr}{COLUMN_LABELS[tc]}{tr}"

    @staticmethod
    def _parse_move(text):
        """Parse 'B2E2' (or 'b2-e2') into (from_row, from_col, to_row, to_col)."""
        if not isinstance(text, str):
            return None
        cleaned = re.sub(r"[\s\-]", "", text).upper()
        match = re.fullmatch(r"([A-I])(\d)([A-I])(\d)", cleaned)
        if not match:
            return None
        fc = COLUMN_LABELS.index(match.group(1))
        fr = int(match.group(2))
        tc = COLUMN_LABELS.index(match.group(3))
        tr = int(match.group(4))
        return fr, fc, tr, tc

    # ----- rules -----
    def _side_to_move(self):
        return RED if len(self.history) % 2 == 0 else BLACK

    def _player_for_side(self, side):
        return self.player1 if side == RED else self.player2

    def _count_between(self, fr, fc, tr, tc):
        grid = self.board.grid
        count = 0
        if fr == tr:
            step = 1 if tc > fc else -1
            for c in range(fc + step, tc, step):
                if grid[fr][c] is not None:
                    count += 1
        elif fc == tc:
            step = 1 if tr > fr else -1
            for r in range(fr + step, tr, step):
                if grid[r][fc] is not None:
                    count += 1
        return count

    def _pattern_allows(self, fr, fc, tr, tc):
        """Check the movement pattern of the piece at (fr, fc) only."""
        grid = self.board.grid
        piece = grid[fr][fc]
        if piece is None:
            return False
        kind = piece.upper()
        side = side_of(piece)
        dr = tr - fr
        dc = tc - fc
        adr, adc = abs(dr), abs(dc)

        if kind == "K":
            return adr + adc == 1 and in_palace(tr, tc, side)
        if kind == "A":
            return adr == 1 and adc == 1 and in_palace(tr, tc, side)
        if kind == "E":
            if adr != 2 or adc != 2:
                return False
            if (side == RED and tr <= 4) or (side == BLACK and tr >= 5):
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
            if dr != 0 and dc != 0:
                return False
            return self._count_between(fr, fc, tr, tc) == 0
        if kind == "C":
            if dr != 0 and dc != 0:
                return False
            between = self._count_between(fr, fc, tr, tc)
            if grid[tr][tc] is None:
                return between == 0
            return between == 1
        if kind == "P":
            forward = -1 if side == RED else 1
            if dr == forward and dc == 0:
                return True
            if dr == 0 and adc == 1 and crossed_river(fr, side):
                return True
            return False
        return False

    def _kings_face(self):
        red_king = self.board.find_king(RED)
        black_king = self.board.find_king(BLACK)
        if red_king is None or black_king is None or red_king[1] != black_king[1]:
            return False
        col = red_king[1]
        low, high = sorted((red_king[0], black_king[0]))
        return all(self.board.grid[r][col] is None for r in range(low + 1, high))

    def _is_valid_move(self, from_row, from_col, to_row, to_col):
        if not (self.board.is_inside(from_row, from_col) and self.board.is_inside(to_row, to_col)):
            return False
        if (from_row, from_col) == (to_row, to_col):
            return False
        grid = self.board.grid
        piece = grid[from_row][from_col]
        if piece is None:
            return False
        target = grid[to_row][to_col]
        if target is not None and side_of(target) == side_of(piece):
            return False
        if not self._pattern_allows(from_row, from_col, to_row, to_col):
            return False
        # Simulate the move to ensure the kings do not face each other.
        grid[to_row][to_col] = piece
        grid[from_row][from_col] = None
        try:
            facing = self._kings_face()
        finally:
            grid[from_row][from_col] = piece
            grid[to_row][to_col] = target
        return not facing

    def _generate_moves(self, side):
        moves = []
        grid = self.board.grid
        sources = [(r, c) for r in range(ROWS) for c in range(COLS)
                   if grid[r][c] is not None and side_of(grid[r][c]) == side]
        for fr, fc in sources:
            for tr in range(ROWS):
                for tc in range(COLS):
                    if self._is_valid_move(fr, fc, tr, tc):
                        moves.append((fr, fc, tr, tc))
        return moves

    def _has_legal_move(self, side):
        return bool(self._generate_moves(side))

    def _is_in_check(self, side):
        king = self.board.find_king(side)
        if king is None:
            return False
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is not None and side_of(piece) != side:
                    if self._pattern_allows(r, c, king[0], king[1]):
                        return True
        return False

    # ----- make / unmake -----
    def _make(self, move):
        fr, fc, tr, tc = move
        grid = self.board.grid
        captured = grid[tr][tc]
        grid[tr][tc] = grid[fr][fc]
        grid[fr][fc] = None
        return captured

    def _unmake(self, move, captured):
        fr, fc, tr, tc = move
        grid = self.board.grid
        grid[fr][fc] = grid[tr][tc]
        grid[tr][tc] = captured

    def _apply(self, fr, fc, tr, tc):
        piece = self.board.grid[fr][fc]
        captured = self._make((fr, fc, tr, tc))
        self.history.append({"fr": fr, "fc": fc, "tr": tr, "tc": tc,
                             "piece": piece, "captured": captured})
        return captured

    def _undo_last(self):
        entry = self.history.pop()
        grid = self.board.grid
        grid[entry["fr"]][entry["fc"]] = entry["piece"]
        grid[entry["tr"]][entry["tc"]] = entry["captured"]
        return entry

    # ----- evaluation and minimax (tips only) -----
    def _evaluate(self):
        """Material score from Red's perspective."""
        score = 0
        grid = self.board.grid
        for r in range(ROWS):
            for c in range(COLS):
                piece = grid[r][c]
                if piece is None:
                    continue
                side = side_of(piece)
                value = PIECE_VALUES[piece.upper()]
                if piece.upper() == "P" and crossed_river(r, side):
                    value += 10
                score += value if side == RED else -value
        return score

    def _minimax(self, depth, side, alpha, beta):
        if depth == 0:
            return self._evaluate()
        moves = self._generate_moves(side)
        if not moves:
            return -MATE_SCORE if side == RED else MATE_SCORE
        if side == RED:
            best = -INF
            for move in moves:
                captured = self._make(move)
                score = self._minimax(depth - 1, BLACK, alpha, beta)
                self._unmake(move, captured)
                best = max(best, score)
                alpha = max(alpha, best)
                if alpha >= beta:
                    break
            return best
        best = INF
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, RED, alpha, beta)
            self._unmake(move, captured)
            best = min(best, score)
            beta = min(beta, best)
            if alpha >= beta:
                break
        return best

    def suggest_move(self, depth=2):
        """Return {'score', 'suggestedMove'} for the side to move, or None."""
        side = self._side_to_move()
        moves = self._generate_moves(side)
        if not moves:
            return None
        best_move = None
        best_score = -INF if side == RED else INF
        for move in moves:
            captured = self._make(move)
            score = self._minimax(depth - 1, opponent(side), -INF, INF)
            self._unmake(move, captured)
            if (side == RED and score > best_score) or (side == BLACK and score < best_score):
                best_score = score
                best_move = move
        return {"score": best_score, "suggestedMove": self._format_move(*best_move)}

    # ----- display -----
    def _style(self):
        return current_display_style(self.config_manager)

    def _show_status(self):
        print()
        print(self.board.render(self._style()))
        mover = self._side_to_move()
        side_name = "红方" if mover == RED else "黑方"
        print(f"第 {len(self.history) + 1} 手 - 轮到 {self._player_for_side(mover).name}（{side_name}）")

    def _print_help(self):
        print("指令：走子如 B2E2（起点列a-i+行0-9，终点列+行）| undo 悔棋（仅限最近一步）| "
              "tip 提示 | forfeit 认输 | save 保存退出 | board 显示棋盘 | help 帮助")

    # ----- game flow -----
    def run(self):
        """Play the battle. Returns 'finished' or 'suspended'."""
        if self.recorder.game_id is None:
            self.recorder.start()
        else:
            self.recorder.log("resume", f"moves={len(self.history)}")
        self._print_help()
        while not self.finished:
            try:
                self._show_status()
                raw = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._suspend()
                return "suspended"
            if self._handle_input(raw) == "suspended":
                return "suspended"
        return "finished"

    def _handle_input(self, raw):
        command = raw.lower()
        if command in SAVE_COMMANDS:
            self._suspend()
            return "suspended"
        if command in HELP_COMMANDS:
            self._print_help()
            return None
        if command in BOARD_COMMANDS:
            return None
        if command in UNDO_COMMANDS:
            self._undo()
            return None
        if command in FORFEIT_COMMANDS:
            self._forfeit()
            return None
        if command in TIP_COMMANDS:
            self._show_tip()
            return None

        parsed = self._parse_move(raw)
        if parsed is None:
            print("走法格式错误，请输入如 B2E2 的起点与终点（列a-i，行0-9）。")
            return None
        fr, fc, tr, tc = parsed
        side = self._side_to_move()
        piece = self.board.get_piece(fr, fc)
        if piece is None:
            print("起点没有棋子。")
            return None
        if side_of(piece) != side:
            print("这不是你的棋子，请走己方棋子。")
            return None
        if not self._is_valid_move(fr, fc, tr, tc):
            print("该走法不符合棋子的走法规则，或会导致双方将帅照面。")
            return None

        captured = self._apply(fr, fc, tr, tc)
        self.can_undo = True
        notation = self._format_move(fr, fc, tr, tc)
        self.recorder.add_move(side, notation)

        if captured is not None and captured.upper() == "K":
            self._conclude(self._player_for_side(side), "吃掉对方将帅")
            return None

        other = opponent(side)
        if not self._has_legal_move(other):
            self._conclude(self._player_for_side(side), "对方无子可动（困毙）")
            return None
        if self._is_in_check(other):
            print("将军！")
        return None

    def _show_tip(self):
        suggestion = self.suggest_move()
        if suggestion is None:
            print("当前没有可用走法。")
            return
        print(f"提示：建议走法 {suggestion['suggestedMove']}，局面评估 {suggestion['score']}（红方视角，仅供参考）")

    def _undo(self):
        if not self.history:
            print("当前没有可以悔的棋。")
            return
        if not self.can_undo:
            print("只能撤销最近一步棋。")
            return
        entry = self._undo_last()
        self.recorder.undo_last_move()
        self.can_undo = False
        notation = self._format_move(entry["fr"], entry["fc"], entry["tr"], entry["tc"])
        self.recorder.log("undo", notation)
        print(f"已撤销最近一步：{notation}")

    def _forfeit(self):
        mover = self._side_to_move()
        answer = input("确认认输？(y/n): ").strip().lower()
        if answer not in ("y", "yes"):
            print("已取消认输。")
            return
        self.recorder.log("forfeit", f"{self._player_for_side(mover).name} forfeited")
        self._conclude(self._player_for_side(opponent(mover)), "认输")

    def _suspend(self):
        self.recorder.flush()
        self.recorder.log("suspend", f"moves={len(self.history)}")
        print("对局已保存为未完成状态，可在「Continue Battle」中恢复。")

    def _conclude(self, winner, reason):
        self.winner = winner
        self.finished = True
        self.result_text = reason
        self.recorder.finish(winner.player_id if winner else None)
        print()
        print(self.board.render(self._style()))
        if winner:
            print(f"对局结束：{winner.name} 获胜（{reason}）")
        else:
            print(f"对局结束：{reason}")
