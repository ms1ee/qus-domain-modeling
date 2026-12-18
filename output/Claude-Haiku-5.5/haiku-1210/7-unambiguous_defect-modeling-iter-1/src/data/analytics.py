"""Data analysis center: activity ranking, win rates, opening heatmap and
frequent move-sequence mining (PrefixSpan-style, in pure Python)."""
import collections
import re
import time

SECONDS_PER_DAY = 86400
WEEKLY = "weekly"
MONTHLY = "monthly"
HEAT_SHADES = ".:-=+*#%@"
GAME_BOARDS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GOMOKU_TOKEN = re.compile(r"^([A-O])(\d{1,2})$")
XIANGQI_TOKEN = re.compile(r"^([a-i])(\d)([a-i])(\d)$")


def sliding_window_count(timestamps, now, window_seconds):
    """Count timestamps inside the window (now - window_seconds, now].

    Uses a sliding window over the time-ordered events: each event enters the
    deque and expired events leave from the left.
    """
    window = collections.deque()
    start = now - window_seconds
    for timestamp in sorted(timestamps):
        if timestamp > now:
            break
        window.append(timestamp)
        while window and window[0] <= start:
            window.popleft()
    return len(window)


def parse_move_target(game_type, token):
    """Return the destination (row, col) of a move token, or None."""
    if not isinstance(token, str):
        return None
    if game_type == "gomoku":
        match = GOMOKU_TOKEN.match(token.strip().upper())
        if not match:
            return None
        col = ord(match.group(1)) - ord("A")
        row = int(match.group(2)) - 1
    elif game_type == "xiangqi":
        match = XIANGQI_TOKEN.match(token.strip().lower())
        if not match:
            return None
        col = ord(match.group(3)) - ord("a")
        row = 9 - int(match.group(4))
    else:
        return None
    rows, cols = GAME_BOARDS[game_type]
    if 0 <= row < rows and 0 <= col < cols:
        return row, col
    return None


def _axis_labels(game_type):
    rows, cols = GAME_BOARDS[game_type]
    if game_type == "gomoku":
        col_labels = [chr(ord("A") + i) for i in range(cols)]
        row_labels = [str(r + 1) for r in range(rows)]
    else:
        col_labels = [chr(ord("a") + i) for i in range(cols)]
        row_labels = [str(9 - r) for r in range(rows)]
    return col_labels, row_labels


class AnalyticsCenter:
    """Computes statistics over the stored battle records."""

    def __init__(self, db_manager, analysis_window_days=7):
        self.db_manager = db_manager
        self.analysis_window_days = analysis_window_days

    # ----- helpers -------------------------------------------------------
    def _player_names(self):
        rows = self.db_manager.fetch_all("SELECT player_id, name FROM players")
        return {row["player_id"]: row["name"] for row in rows}

    def _finished_battles(self, player_id, game_type=None):
        sql = (
            "SELECT * FROM battles WHERE status = 'finished' "
            "AND (player1_id = ? OR player2_id = ?)"
        )
        params = [player_id, player_id]
        if game_type:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db_manager.fetch_all(sql, tuple(params))

    def _move_lists(self, game_type):
        rows = self.db_manager.fetch_all(
            "SELECT move_sequence FROM battles WHERE game_type = ? AND move_sequence <> ''",
            (game_type,),
        )
        return [row["move_sequence"].split() for row in rows]

    def _player_levels(self):
        """Classify every player by historical win rate for opponent-level stats."""
        totals = collections.defaultdict(lambda: [0, 0])
        rows = self.db_manager.fetch_all(
            "SELECT player1_id, player2_id, winner_id FROM battles WHERE status = 'finished'"
        )
        for row in rows:
            for pid in {row["player1_id"], row["player2_id"]}:
                totals[pid][1] += 1
                if row["winner_id"] == pid:
                    totals[pid][0] += 1
        levels = {}
        for pid, (wins, total) in totals.items():
            if total < 3:
                levels[pid] = "unrated"
            elif wins / total >= 0.6:
                levels[pid] = "strong"
            elif wins / total >= 0.4:
                levels[pid] = "medium"
            else:
                levels[pid] = "weak"
        return levels

    # ----- activity ------------------------------------------------------
    def get_activity_ranking(self, days=None):
        """Return [(player name, battle count)] within the last `days` days."""
        days = self.analysis_window_days if days is None else days
        now = time.time()
        names = self._player_names()
        rows = self.db_manager.fetch_all("SELECT player1_id, player2_id, start_time FROM battles")
        per_player = collections.defaultdict(list)
        for row in rows:
            if row["start_time"] is None:
                continue
            for pid in {row["player1_id"], row["player2_id"]}:
                per_player[pid].append(row["start_time"])
        ranking = []
        for pid, times in per_player.items():
            count = sliding_window_count(times, now, days * SECONDS_PER_DAY)
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----------------------------------------------------
    def get_win_rate(self, player_id, game_type=None):
        battles = self._finished_battles(player_id, game_type)
        if not battles:
            return 0.0
        wins = sum(1 for battle in battles if battle["winner_id"] == player_id)
        return wins / len(battles)

    def get_win_rate_by_period(self, player_id, period=WEEKLY, game_type=None):
        """Return [(period label, win rate, total battles)] sorted by period."""
        if period not in (WEEKLY, MONTHLY):
            raise ValueError("period must be 'weekly' or 'monthly'")
        fmt = "%Y-W%W" if period == WEEKLY else "%Y-%m"
        buckets = collections.defaultdict(lambda: [0, 0])
        for battle in self._finished_battles(player_id, game_type):
            key = time.strftime(fmt, time.localtime(battle["start_time"]))
            buckets[key][1] += 1
            if battle["winner_id"] == player_id:
                buckets[key][0] += 1
        return [
            (key, (wins / total) if total else 0.0, total)
            for key, (wins, total) in sorted(buckets.items())
        ]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {level: (win rate, total battles)} against each opponent level."""
        levels = self._player_levels()
        buckets = collections.defaultdict(lambda: [0, 0])
        for battle in self._finished_battles(player_id, game_type):
            opponent = (
                battle["player2_id"] if battle["player1_id"] == player_id else battle["player1_id"]
            )
            level = levels.get(opponent, "unrated")
            buckets[level][1] += 1
            if battle["winner_id"] == player_id:
                buckets[level][0] += 1
        return {
            level: ((wins / total) if total else 0.0, total)
            for level, (wins, total) in buckets.items()
        }

    # ----- opening heatmap -----------------------------------------------
    def build_opening_heatmap(self, game_type="gomoku", opening_moves=5):
        """Return an ASCII heatmap of destinations of the opening moves."""
        if game_type not in GAME_BOARDS:
            raise ValueError("unsupported game type")
        rows, cols = GAME_BOARDS[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for tokens in self._move_lists(game_type):
            for token in tokens[:opening_moves]:
                position = parse_move_target(game_type, token)
                if position is not None:
                    counts[position[0]][position[1]] += 1
        peak = max(max(row) for row in counts)
        title_game = "五子棋" if game_type == "gomoku" else "中国象棋"
        title = f"开局热力图（{title_game}，前 {opening_moves} 手落点分布）"
        if peak == 0:
            return title + "\n暂无足够的对局数据。"
        col_labels, row_labels = _axis_labels(game_type)
        lines = [title, "    " + " ".join(col_labels)]
        shades = HEAT_SHADES
        for r in range(rows):
            cells = []
            for c in range(cols):
                value = counts[r][c]
                if value == 0:
                    cells.append("+")
                else:
                    index = min(len(shades) - 1, (value * len(shades)) // (peak + 1))
                    cells.append(shades[index])
            lines.append(f"{row_labels[r]:>3} " + " ".join(cells))
        lines.append(f"图例: '+'=0 次, '.'=低频, '@'=高频（峰值 {peak} 次）")
        return "\n".join(lines)

    # ----- sequence mining -----------------------------------------------
    def mine_frequent_sequences(self, game_type="gomoku", min_support=2,
                                max_length=3, prefix_length=10, top_n=20):
        """Mine frequent ordered move patterns (length >= 2) from opening moves."""
        sequences = [tokens[:prefix_length] for tokens in self._move_lists(game_type)]
        if not sequences:
            return []
        projected = [(index, 0) for index in range(len(sequences))]
        found = []
        self._prefixspan(sequences, projected, (), min_support, max_length, found)
        patterns = [(pattern, support) for pattern, support in found if len(pattern) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    def _prefixspan(self, sequences, projected, prefix, min_support, max_length, out):
        counts = collections.Counter()
        for seq_index, pos in projected:
            seen = set()
            for item in sequences[seq_index][pos:]:
                if item not in seen:
                    seen.add(item)
                    counts[item] += 1
        for item in sorted(counts):
            support = counts[item]
            if support < min_support:
                continue
            new_prefix = prefix + (item,)
            out.append((new_prefix, support))
            if len(new_prefix) >= max_length:
                continue
            new_projected = []
            for seq_index, pos in projected:
                seq = sequences[seq_index]
                for j in range(pos, len(seq)):
                    if seq[j] == item:
                        new_projected.append((seq_index, j + 1))
                        break
            self._prefixspan(sequences, new_projected, new_prefix, min_support, max_length, out)

    # ----- export --------------------------------------------------------
    def build_export_rows(self, kind):
        """Return (headers, rows, descriptions) for 'activity', 'win_rate' or 'sequences'."""
        if kind == "activity":
            headers = ["player_name", "battle_count"]
            rows = [[name, count] for name, count in self.get_activity_ranking()]
            descriptions = {
                "player_name": "玩家名称",
                "battle_count": f"最近 {self.analysis_window_days} 天内参与的对局次数（滑动窗口统计）",
            }
        elif kind == "win_rate":
            headers = ["player_id", "player_name", "game_type",
                       "total_finished_battles", "win_rate"]
            rows = []
            names = self._player_names()
            for player in self.db_manager.fetch_all("SELECT player_id FROM players ORDER BY player_id"):
                pid = player["player_id"]
                for game_type in (None, "gomoku", "xiangqi"):
                    total = len(self._finished_battles(pid, game_type))
                    rate = self.get_win_rate(pid, game_type)
                    rows.append([pid, names.get(pid, pid), game_type or "all",
                                 total, f"{rate:.4f}"])
            descriptions = {
                "player_id": "玩家ID",
                "player_name": "玩家名称",
                "game_type": "棋类（all 表示全部）",
                "total_finished_battles": "已结束对局数",
                "win_rate": "胜率（0-1）",
            }
        elif kind == "sequences":
            headers = ["game_type", "pattern", "support", "length"]
            rows = []
            for game_type in ("gomoku", "xiangqi"):
                for pattern, support in self.mine_frequent_sequences(game_type):
                    rows.append([game_type, " ".join(pattern), support, len(pattern)])
            descriptions = {
                "game_type": "棋类",
                "pattern": "高频走法序列（按顺序，不要求相邻）",
                "support": "出现的对局数",
                "length": "序列长度",
            }
        else:
            raise ValueError("unknown export kind")
        return headers, rows, descriptions
