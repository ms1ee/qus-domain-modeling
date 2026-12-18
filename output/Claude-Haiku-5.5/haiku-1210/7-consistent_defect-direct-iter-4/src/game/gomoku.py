"""Gomoku (five-in-a-row) battle module."""

import re
import time

BOARD_SIZE = 15
BLACK = 1
WHITE = 2
EMPTY = None
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
SYMBOLS = {BLACK: "●", WHITE: "○", EMPTY: "+"}
COLOR_NAMES = {BLACK: "黑方", WHITE: "白方"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
WIN_LENGTH = 5
CACHE_INTERVAL = 5
STYLE_CELL_WIDTH = {"compact": 2, "standard": 3, "expanded": 4}
POSITION_PATTERN = re.compile(r"^([A-Oa-o])\s*(\d{1,2})$")


class GomokuBoard:
    """15x15 board. grid[row][col] holds BLACK, WHITE or EMPTY (None)."""

    def __init__(self, size=BOARD_SIZE):
        self.size = size
        self.grid = [[EMPTY] * size for _ in range(size)]

    def place_piece(self, row, col, piece):
        self.grid[row][col] = piece

    def get_piece(self, row, col):
        return self.grid[row][col]

    def is_inside(self, row, col):
        return 0 <= row < self.size and 0 <= col < self.size

    def is_full(self):
        return all(cell is not EMPTY for line in self.grid for cell in line)

    def render(self, style="standard"):
        width = STYLE_CELL_WIDTH.get(style, 3)
        show_labels = style != "compact"
        lines = []
        if show_labels:
            header = "    " + "".join(
                letter.center(width) for letter in COLUMN_LETTERS[:self.size]
            )
            lines.append(header.rstrip())
        for row in range(self.size):
            cells = "".join(
                SYMBOLS.get(self.grid[row][col], "?").center(width)
                for col in range(self.size)
            )
            prefix = f"{row + 1:>3} " if show_labels else ""
            lines.append((prefix + cells).rstrip())
            if style == "expanded":
                lines.append("")
        return "\n".join(lines)


class GomokuGame:
    """A two-player gomoku match. Constructing the game does not start it."""

    def __init__(self, player1, player2, db_manager, config_manager, game_id=None, move_sequence=""):
        self.player1 = player1          # plays black first
        self.player2 = player2          # plays white
        self.db_manager = db_manager
        self.config_manager = config_manager
        self.board = GomokuBoard()
        self.moves = []                 # list of dicts: row, col, color, previous
        self.operation_log = []
        self.can_undo = False
        self.game_id = game_id
        self.start_time = None
        self.winner = None
        self.finished = False
        self.is_draw = False
        if game_id is not None:
            record = db_manager.get_game(game_id)
            if record is not None:
                self.start_time = record["start_time"]
            if move_sequence:
                self._load_sequence(move_sequence)

    # ----- basic state ---------------------------------------------------
    def current_color(self):
        return BLACK if len(self.moves) % 2 == 0 else WHITE

    def current_player(self):
        return self.player1 if self.current_color() == BLACK else self.player2

    def move_sequence_text(self):
        return ",".join(self._move_token(move["row"], move["col"]) for move in self.moves)

    @staticmethod
    def _move_token(row, col):
        return f"{COLUMN_LETTERS[col]}{row + 1}"

    def _log(self, text):
        stamp = time.strftime("%H:%M:%S")
        self.operation_log.append(f"[{stamp}] {text}")

    # ----- coordinate and rule helpers -----------------------------------
    def _parse_position(self, text):
        """Parse a coordinate such as 'A10' into a 0-based (row, col), or None."""
        if not isinstance(text, str):
            return None
        match = POSITION_PATTERN.match(text.strip())
        if not match:
            return None
        col = COLUMN_LETTERS.index(match.group(1).upper())
        row = int(match.group(2)) - 1
        if not (0 <= row < BOARD_SIZE):
            return None
        return (row, col)

    def _is_valid_move(self, row, col):
        """A move is valid if it is on the board and does not repeat the same colour on a cell.

        Placing the opposite colour on an occupied cell replaces that piece.
        """
        if not self.board.is_inside(row, col):
            return False
        if self.board.get_piece(row, col) == self.current_color():
            return False
        return True

    def _line_cells(self, row, col, dr, dc):
        """Depth-first search over the same-coloured run through (row, col) along one axis."""
        piece = self.board.get_piece(row, col)
        visited = {(row, col)}
        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            for sr, sc in ((dr, dc), (-dr, -dc)):
                nr, nc = r + sr, c + sc
                if (
                    self.board.is_inside(nr, nc)
                    and (nr, nc) not in visited
                    and self.board.get_piece(nr, nc) == piece
                ):
                    visited.add((nr, nc))
                    stack.append((nr, nc))
        return list(visited)

    def _open_ends(self, cells, dr, dc):
        """Number of empty cells directly beyond both ends of a run."""
        def key(cell):
            return cell[0] * dr + cell[1] * dc

        first = min(cells, key=key)
        last = max(cells, key=key)
        open_count = 0
        for r, c in ((first[0] - dr, first[1] - dc), (last[0] + dr, last[1] + dc)):
            if self.board.is_inside(r, c) and self.board.get_piece(r, c) is EMPTY:
                open_count += 1
        return open_count

    def _check_win(self, row, col):
        """True if the piece at (row, col) forms five or more in a row."""
        if self.board.get_piece(row, col) is EMPTY:
            return False
        for dr, dc in DIRECTIONS:
            if len(self._line_cells(row, col, dr, dc)) >= WIN_LENGTH:
                return True
        return False

    def _threat_message(self, row, col):
        """Pre-check for four-in-a-row (urgent) and three-in-a-row (advanced) warnings."""
        if self.board.get_piece(row, col) is EMPTY:
            return None
        advanced = None
        for dr, dc in DIRECTIONS:
            cells = self._line_cells(row, col, dr, dc)
            length = len(cells)
            if length < 3:
                continue
            ends = self._open_ends(cells, dr, dc)
            if length >= 4 and ends >= 1:
                return "【四连预警】存在可形成五连的威胁，请注意防守！"
            if length == 3 and ends == 2:
                advanced = "【三步预警】出现开放三连，可能在数步内形成四连。"
        return advanced

    # ----- moves ---------------------------------------------------------
    def _apply_move(self, row, col):
        color = self.current_color()
        previous = self.board.get_piece(row, col)
        self.board.place_piece(row, col, color)
        self.moves.append({"row": row, "col": col, "color": color, "previous": previous})
        self.can_undo = True
        return self._check_win(row, col)

    def _undo_last_move(self):
        if not self.moves:
            return False, "当前没有可以撤销的落子。"
        if not self.can_undo:
            return False, "只能撤销最后一步落子，且不能连续撤销。"
        last = self.moves.pop()
        self.board.place_piece(last["row"], last["col"], last["previous"])
        self.can_undo = False
        self._log(f"撤销落子 {self._move_token(last['row'], last['col'])}")
        return True, "已撤销最后一步落子。"

    def _load_sequence(self, sequence_text):
        tokens = [token.strip() for token in sequence_text.split(",") if token.strip()]
        for token in tokens:
            position = self._parse_position(token)
            if position is None or not self._is_valid_move(*position):
                raise ValueError(f"invalid move in record: {token}")
            self._apply_move(*position)
            if self._check_win(*position):
                self.finished = True
                self.winner = None
                break

    # ----- persistence ---------------------------------------------------
    def _create_record(self):
        self.start_time = time.time()
        self.game_id = self.db_manager.create_game_record(
            "gomoku", self.player1.player_id, self.player2.player_id, self.start_time
        )

    def _persist(self):
        if self.game_id is not None:
            self.db_manager.update_game_progress(
                self.game_id, self.move_sequence_text(), len(self.moves)
            )

    def _finish(self, winner, draw=False):
        self.finished = True
        self.winner = winner
        self.is_draw = draw
        if self.game_id is not None:
            self.db_manager.finish_game(
                self.game_id,
                winner.player_id if winner is not None else None,
                time.time(),
                len(self.moves),
                self.move_sequence_text(),
            )

    def _suspend(self):
        self._persist()
        print("对局已保存，可稍后通过【继续对局】恢复。")

    # ----- display and commands ------------------------------------------
    def _display_style(self):
        return self.config_manager.get_display_style()

    def _show_board(self):
        print(self.board.render(self._display_style()))

    def _print_help(self):
        print("可用命令：")
        print("  坐标 (如 H8)  在该位置落子；若该位置为对方棋子则替换之")
        print("  undo / 悔棋   撤销最后一步落子（仅一步）")
        print("  forfeit / 认输  当前玩家认输")
        print("  log           查看操作日志")
        print("  save / 退出    保存并返回主菜单（可稍后继续）")

    def _handle_move(self, text):
        position = self._parse_position(text)
        if position is None:
            print("输入格式错误，请使用如 A10 的坐标格式（列A-O，行1-15）。")
            return
        row, col = position
        if not self._is_valid_move(row, col):
            if self.board.is_inside(row, col):
                print("该位置已有同色棋子，不能重复落子。")
            else:
                print("坐标超出棋盘范围。")
            return

        mover = self.current_player()
        color = self.current_color()
        won = self._apply_move(row, col)
        self._log(f"{mover.name}({COLOR_NAMES[color]}) 落子 {self._move_token(row, col)}")

        if won:
            print(f"五连成功！{mover.name} 获胜。")
            self._finish(mover)
            return
        if self.board.is_full():
            print("棋盘已满，对局平局。")
            self._finish(None, draw=True)
            return
        if len(self.moves) % CACHE_INTERVAL == 0:
            self._persist()
        warning = self._threat_message(row, col)
        if warning:
            print(warning)

    def _handle_undo(self):
        ok, message = self._undo_last_move()
        print(message)
        if ok:
            self._persist()

    def _handle_forfeit(self):
        loser = self.current_player()
        winner = self.player2 if loser is self.player1 else self.player1
        self._log(f"{loser.name} 认输")
        print(f"{loser.name} 认输，{winner.name} 获胜。")
        self._finish(winner)

    def run(self):
        """Interactive game loop."""
        if self.finished:
            return
        if self.game_id is None:
            self._create_record()
        print("=== 五子棋对局开始 ===")
        print(f"黑方(●): {self.player1.name}    白方(○): {self.player2.name}")
        print("输入 help 查看命令。")
        while not self.finished:
            self._show_board()
            player = self.current_player()
            print(f"当前回合: {player.name} ({COLOR_NAMES[self.current_color()]})")
            try:
                text = input("请输入落子坐标或命令: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                self._suspend()
                return
            if not text:
                print("输入不能为空，请重新输入。")
                continue
            command = text.lower()
            if command in ("undo", "悔棋"):
                self._handle_undo()
            elif command in ("forfeit", "认输"):
                self._handle_forfeit()
            elif command in ("save", "exit", "quit", "退出", "保存"):
                self._suspend()
                return
            elif command in ("help", "帮助", "?"):
                self._print_help()
            elif command in ("log", "日志"):
                for entry in self.operation_log[-20:]:
                    print(entry)
                if not self.operation_log:
                    print("暂无操作日志。")
            else:
                self._handle_move(text)
        self._show_board()
        if self.is_draw:
            print("对局结束：平局。")
        elif self.winner is not None:
            print(f"对局结束：{self.winner.name} 获胜。")
