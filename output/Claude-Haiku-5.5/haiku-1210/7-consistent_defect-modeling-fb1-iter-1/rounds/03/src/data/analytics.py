"""Data analytics: activity ranking, win rates, move pattern mining, heatmaps and CSV export."""
import bisect
import csv
import datetime
import time
from collections import Counter, defaultdict

SECONDS_PER_DAY = 86400
HEATMAP_SHADES = " .:-=+*#%@"
OPENING_MOVE_LIMIT = 20
PATTERN_LENGTHS = (2, 3)
LEVEL_GAMES_PER_STEP = 5
MAX_LEVEL = 10
GAME_BOARDS = {"gomoku": (15, 15), "xiangqi": (10, 9)}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GOMOKU_LETTERS = "ABCDEFGHIJKLMNO"
XIANGQI_LETTERS = "abcdefghi"


def _normalize_period(period_type):
    if period_type in ("weekly", "week"):
        return "weekly"
    if period_type in ("monthly", "month"):
        return "monthly"
    raise ValueError("unknown period type: %r" % (period_type,))


def _period_start(timestamp, period):
    day = datetime.date.fromtimestamp(timestamp)
    if period == "weekly":
        day = day - datetime.timedelta(days=day.weekday())
    else:
        day = day.replace(day=1)
    return day.isoformat()


def _parse_destination(game_type, token):
    """Return the 0-based (row, col) grid position where a move token ends, or None."""
    rows, cols = GAME_BOARDS[game_type]
    if game_type == "gomoku":
        if len(token) < 2 or not token[0].isalpha() or not token[1:].isdigit():
            return None
        col = GOMOKU_LETTERS.find(token[0].upper())
        row = int(token[1:]) - 1
    else:
        if len(token) < 4:
            return None
        dest = token[-2:]
        if not dest[1].isdigit():
            return None
        col = XIANGQI_LETTERS.find(dest[0].lower())
        row = int(dest[1])
    if col < 0 or not (0 <= row < rows and 0 <= col < cols):
        return None
    return row, col


def _cell_label(game_type, row, col):
    if game_type == "gomoku":
        return "%s%d" % (GOMOKU_LETTERS[col], row + 1)
    return "%s%d" % (XIANGQI_LETTERS[col], row)


def _shade_index(count, peak):
    if count <= 0 or peak <= 0:
        return 0
    index = 1 + round((count / peak) * (len(HEATMAP_SHADES) - 2))
    return min(index, len(HEATMAP_SHADES) - 1)


def _render_heatmap(game_type, grid):
    rows, cols = GAME_BOARDS[game_type]
    letters = GOMOKU_LETTERS if game_type == "gomoku" else XIANGQI_LETTERS
    peak = max((max(line) for line in grid), default=0)
    lines = [
        "开局热力图 (%s, 每步落点统计)" % GAME_LABELS[game_type],
        "    " + "".join("%s " % letters[c] for c in range(cols)),
    ]
    if game_type == "gomoku":
        row_order = list(range(rows - 1, -1, -1))
    else:
        row_order = list(range(rows))
    for r in row_order:
        label = str(r + 1) if game_type == "gomoku" else str(r)
        cells = "".join(HEATMAP_SHADES[_shade_index(grid[r][c], peak)] + " " for c in range(cols))
        lines.append("%3s %s" % (label, cells))
    lines.append("图例(低->高): '%s'  最大落点次数=%d" % (HEATMAP_SHADES, peak))
    return "\n".join(lines)


class AnalyticsCenter:
    """Statistics over battles stored in the database."""

    def __init__(self, db_manager, clock=None):
        self.db = db_manager
        self._clock = clock or time.time

    # ------------------------------------------------------------- helpers
    def _finished(self, game_type=None):
        return self.db.list_finished_games(game_type)

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    @staticmethod
    def _opponent(game, player_id):
        return game["player2_id"] if game["player1_id"] == player_id else game["player1_id"]

    def _player_levels(self):
        """Level = 1 + finished games // 5 (capped at 10), computed over all finished games."""
        counts = Counter()
        for game in self._finished():
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
        return {
            pid: min(MAX_LEVEL, 1 + n // LEVEL_GAMES_PER_STEP) for pid, n in counts.items()
        }

    # ------------------------------------------------------ activity ranking
    def get_activity_ranking(self, days):
        """Sliding-window battle frequency ranking. Returns [(player name, battle count)]."""
        now = self._clock()
        window_start = now - days * SECONDS_PER_DAY
        timestamps = defaultdict(list)
        for game in self.db.list_games():
            for pid in (game["player1_id"], game["player2_id"]):
                timestamps[pid].append(game["start_time"])
        names = self._names()
        ranking = []
        for pid, times in timestamps.items():
            times.sort()
            low = bisect.bisect_left(times, window_start)
            high = bisect.bisect_right(times, now)
            count = high - low
            if count > 0:
                ranking.append((names.get(pid, pid), count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # --------------------------------------------------------------- win rate
    def get_win_rate(self, player_id, game_type=None):
        games = [
            g for g in self._finished(game_type)
            if player_id in (g["player1_id"], g["player2_id"])
        ]
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_win_rate_by_period(self, game_type, period_type, player_id=None):
        """Win rates bucketed by week or month. Returns list of period dicts."""
        period = _normalize_period(period_type)
        buckets = defaultdict(lambda: {"games": 0, "wins": 0})
        for game in self._finished(game_type):
            participants = [game["player1_id"], game["player2_id"]]
            if player_id is not None:
                participants = [pid for pid in participants if pid == player_id]
            key = _period_start(game["start_time"], period)
            for pid in participants:
                buckets[key]["games"] += 1
                if game["winner_id"] == pid:
                    buckets[key]["wins"] += 1
        result = []
        for start in sorted(buckets):
            bucket = buckets[start]
            result.append({
                "periodStart": start,
                "games": bucket["games"],
                "wins": bucket["wins"],
                "winRate": round(bucket["wins"] / bucket["games"], 4),
            })
        return result

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Win rate of a player grouped by opponent level. Returns {level: stats}."""
        levels = self._player_levels()
        buckets = defaultdict(lambda: {"games": 0, "wins": 0})
        for game in self._finished(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            level = levels.get(self._opponent(game, player_id), 1)
            buckets[level]["games"] += 1
            if game["winner_id"] == player_id:
                buckets[level]["wins"] += 1
        result = {}
        for level in sorted(buckets):
            bucket = buckets[level]
            result[level] = {
                "games": bucket["games"],
                "wins": bucket["wins"],
                "winRate": round(bucket["wins"] / bucket["games"], 4),
            }
        return result

    # ------------------------------------------------------- pattern mining
    def mine_move_patterns(self, game_type, min_support=0.3, top_n=10):
        """Mine frequent contiguous opening move sequences (SPMF-style support counting)."""
        sequences = []
        for game in self._finished(game_type):
            tokens = game["move_sequence"].split()[:OPENING_MOVE_LIMIT]
            if tokens:
                sequences.append(tokens)
        total = len(sequences)
        if total == 0:
            return []
        support_counter = Counter()
        for tokens in sequences:
            seen = set()
            for length in PATTERN_LENGTHS:
                for i in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[i:i + length]))
            support_counter.update(seen)
        patterns = []
        for pattern, frequency in support_counter.items():
            support = frequency / total
            if frequency >= 2 and support >= min_support:
                patterns.append({
                    "sequence": " ".join(pattern),
                    "frequency": frequency,
                    "support": round(support, 4),
                })
        patterns.sort(key=lambda p: (-p["frequency"], -len(p["sequence"]), p["sequence"]))
        return patterns[:top_n]

    # -------------------------------------------------------------- heatmap
    def get_opening_heatmap(self, game_type):
        """Count every move's landing point across all finished games and render ASCII heatmap."""
        if game_type not in GAME_BOARDS:
            raise ValueError("unknown game type: %r" % (game_type,))
        rows, cols = GAME_BOARDS[game_type]
        counts = Counter()
        for game in self._finished(game_type):
            for token in game["move_sequence"].split():
                position = _parse_destination(game_type, token)
                if position is not None:
                    counts[position] += 1
        grid = [[counts.get((r, c), 0) for c in range(cols)] for r in range(rows)]
        return {
            "gameType": game_type,
            "heatmapData": _render_heatmap(game_type, grid),
            "generatedAt": datetime.datetime.fromtimestamp(self._clock()).isoformat(
                sep=" ", timespec="seconds"
            ),
            "counts": grid,
            "total": sum(counts.values()),
        }

    # --------------------------------------------------------------- export
    def export_csv(self, file_path, days=7):
        """Export analysis results to CSV with field description headers."""
        now = self._clock()
        generated = datetime.datetime.fromtimestamp(now).isoformat(sep=" ", timespec="seconds")
        names = self._names()
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["# 棋类对战数据分析导出"])
            writer.writerow(["# 生成时间", generated])
            writer.writerow([])

            writer.writerow([
                "# [activity_ranking] 近N天对局频次排名; rank=排名, player_name=玩家名称, "
                "battle_count=统计窗口内对局数, window_days=统计天数"
            ])
            writer.writerow(["rank", "player_name", "battle_count", "window_days"])
            for index, (name, count) in enumerate(self.get_activity_ranking(days), 1):
                writer.writerow([index, name, count, days])
            writer.writerow([])

            writer.writerow([
                "# [player_win_rate] 玩家胜率; player_name=玩家名称, game_type=游戏类型"
                "(all为全部), games=对局数, wins=胜场, win_rate=胜率(0-1)"
            ])
            writer.writerow(["player_name", "game_type", "games", "wins", "win_rate"])
            for pid, name in names.items():
                for gt in ("all", "gomoku", "xiangqi"):
                    game_filter = None if gt == "all" else gt
                    games = [
                        g for g in self._finished(game_filter)
                        if pid in (g["player1_id"], g["player2_id"])
                    ]
                    wins = sum(1 for g in games if g["winner_id"] == pid)
                    writer.writerow([name, gt, len(games), wins,
                                     round(self.get_win_rate(pid, game_filter), 4)])
            writer.writerow([])

            writer.writerow([
                "# [period_win_rate] 周/月胜率统计; game_type=游戏类型, period_type=统计周期, "
                "period_start=周期起始日, games=对局数, wins=胜场, win_rate=胜率"
            ])
            writer.writerow(["game_type", "period_type", "period_start", "games", "wins", "win_rate"])
            for gt in ("gomoku", "xiangqi"):
                for period in ("weekly", "monthly"):
                    for item in self.get_win_rate_by_period(gt, period):
                        writer.writerow([gt, period, item["periodStart"], item["games"],
                                         item["wins"], item["winRate"]])
            writer.writerow([])

            writer.writerow([
                "# [move_patterns] 高频走法序列; game_type=游戏类型, sequence=走法序列, "
                "frequency=出现对局数, support=支持度"
            ])
            writer.writerow(["game_type", "sequence", "frequency", "support"])
            for gt in ("gomoku", "xiangqi"):
                for pattern in self.mine_move_patterns(gt):
                    writer.writerow([gt, pattern["sequence"], pattern["frequency"],
                                     pattern["support"]])
            writer.writerow([])

            writer.writerow([
                "# [opening_heatmap] 开局热力图; game_type=游戏类型, coordinate=落点坐标, "
                "count=落子次数"
            ])
            writer.writerow(["game_type", "coordinate", "count"])
            for gt in ("gomoku", "xiangqi"):
                rows, cols = GAME_BOARDS[gt]
                heat = self.get_opening_heatmap(gt)["counts"]
                for r in range(rows):
                    for c in range(cols):
                        if heat[r][c] > 0:
                            writer.writerow([gt, _cell_label(gt, r, c), heat[r][c]])
        return {"filePath": file_path, "format": "CSV", "generatedAt": generated}
