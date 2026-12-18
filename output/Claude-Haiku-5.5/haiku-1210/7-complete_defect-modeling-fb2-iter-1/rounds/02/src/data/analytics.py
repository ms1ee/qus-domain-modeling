"""Data analysis center: activity ranking, win rates, opening mining, CSV export."""

import csv
import os
import time
import uuid
from collections import Counter, deque
from datetime import datetime

from game.gomoku import BOARD_SIZE as GOMOKU_SIZE
from game.gomoku import COLUMN_LABELS as GOMOKU_COLUMNS
from game.gomoku import parse_gomoku_notation
from game.xiangqi import COLS as XIANGQI_COLS
from game.xiangqi import ROWS as XIANGQI_ROWS
from game.xiangqi import parse_xiangqi_notation

SECONDS_PER_DAY = 86400
HEAT_CHARS = " .:-=+*#%@"
OPENING_MOVES = 6


def _normalize_id(value):
    """Accept either a player ID string or an object with a player_id attribute."""
    if value is None:
        return None
    return getattr(value, "player_id", value)


def _to_timestamp(value):
    if isinstance(value, datetime):
        return value.timestamp()
    return float(value)


def _opponent_level(total_finished_games):
    if total_finished_games < 5:
        return "beginner"
    if total_finished_games < 15:
        return "intermediate"
    return "advanced"


def render_heatmap(counts, game_type):
    """Render a 2D count matrix as an ASCII heatmap."""
    rows = len(counts)
    cols = len(counts[0]) if rows else 0
    peak = max((max(row) for row in counts), default=0)

    if game_type == "gomoku":
        def col_label(c):
            return GOMOKU_COLUMNS[c]

        def row_label(r):
            return str(r + 1)
    else:
        def col_label(c):
            return chr(97 + c)

        def row_label(r):
            return str(r)

    lines = ["   " + "".join(f"{col_label(c)} " for c in range(cols))]
    for r in range(rows):
        cells = []
        for c in range(cols):
            if peak == 0:
                ch = HEAT_CHARS[0]
            else:
                idx = round(counts[r][c] / peak * (len(HEAT_CHARS) - 1))
                ch = HEAT_CHARS[idx]
            cells.append(ch + " ")
        lines.append(f"{row_label(r):>2} " + "".join(cells))
    lines.append(f"图例: '{HEAT_CHARS}' 由低到高 (峰值={peak})")
    return "\n".join(lines)


class AnalyticsCenter:
    """Computes statistics from the battle database."""

    def __init__(self, db_manager, analysis_window_days=7):
        self.db = db_manager
        self.analysis_window_days = analysis_window_days

    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    @staticmethod
    def _evict(window, counts, cutoff):
        while window and window[0][0] < cutoff:
            _, p1, p2 = window.popleft()
            counts[p1] -= 1
            counts[p2] -= 1

    # Player activity ------------------------------------------------------
    def get_activity_ranking(self, days=None):
        """Sliding-window ranking of battle counts over the last N days.

        Returns a list of (player name, battle count) sorted by count descending.
        Only players with at least one battle in the window are listed.
        """
        window_days = self.analysis_window_days if days is None else days
        window_seconds = window_days * SECONDS_PER_DAY
        now = time.time()
        names = self._player_names()
        events = sorted(
            (_to_timestamp(g["start_time"]), g["player1_id"], g["player2_id"])
            for g in self.db.list_games()
            if _to_timestamp(g["start_time"]) <= now
        )
        window = deque()
        counts = Counter()
        for ts, p1, p2 in events:
            window.append((ts, p1, p2))
            counts[p1] += 1
            counts[p2] += 1
            self._evict(window, counts, ts - window_seconds)
        self._evict(window, counts, now - window_seconds)

        ranking = []
        for pid, name in names.items():
            count = counts.get(pid, 0)
            if count > 0:
                ranking.append((name, count))
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # Win rates ------------------------------------------------------------
    def _games_for_player(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        return [
            g for g in self.db.list_finished_games()
            if pid in (g["player1_id"], g["player2_id"])
            and (game_type is None or g["game_type"] == game_type)
        ]

    def get_win_rate(self, player_id, game_type=None):
        pid = _normalize_id(player_id)
        games = self._games_for_player(pid, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    @staticmethod
    def _period_key(timestamp, period_type):
        dt = datetime.fromtimestamp(_to_timestamp(timestamp))
        if period_type == "weekly":
            iso_year, iso_week, _ = dt.isocalendar()
            return f"{iso_year}-W{iso_week:02d}"
        if period_type == "monthly":
            return f"{dt.year}-{dt.month:02d}"
        raise ValueError(f"unsupported period type: {period_type}")

    def get_win_rate_statistics(self, game_type=None, period_type="weekly"):
        """Win rate grouped by game type, period and opponent level."""
        finished = [
            g for g in self.db.list_finished_games()
            if game_type is None or g["game_type"] == game_type
        ]
        names = self._player_names()
        totals = Counter()
        for g in finished:
            totals[g["player1_id"]] += 1
            totals[g["player2_id"]] += 1

        buckets = {}
        for g in finished:
            period = self._period_key(g["start_time"], period_type)
            for me, opp in ((g["player1_id"], g["player2_id"]),
                            (g["player2_id"], g["player1_id"])):
                level = _opponent_level(totals[opp])
                key = (g["game_type"], period, level, me)
                stat = buckets.setdefault(key, [0, 0])
                stat[0] += 1
                if g["winner_id"] == me:
                    stat[1] += 1

        results = []
        for (gt, period, level, pid), (games, wins) in sorted(buckets.items()):
            results.append({
                "gameType": gt,
                "periodType": period_type,
                "period": period,
                "opponentLevel": level,
                "playerId": pid,
                "playerName": names.get(pid, pid),
                "games": games,
                "winRate": round(wins / games, 4),
            })
        return results

    # Opening analysis (sequential pattern mining) -----------------------
    @staticmethod
    def mine_frequent_sequences(sequences, min_support=2, max_length=3):
        """PrefixSpan-style sequential pattern mining.

        Returns a list of (pattern tuple, support) sorted by support descending.
        """
        results = {}

        def grow(prefix, projections):
            if len(prefix) >= max_length:
                return
            candidates = {}
            for sid, pos in projections:
                seq = sequences[sid]
                first_seen = {}
                for j in range(pos, len(seq)):
                    if seq[j] not in first_seen:
                        first_seen[seq[j]] = j
                for item, j in first_seen.items():
                    candidates.setdefault(item, []).append((sid, j + 1))
            for item in sorted(candidates):
                proj = candidates[item]
                if len(proj) >= min_support:
                    new_prefix = prefix + (item,)
                    results[new_prefix] = len(proj)
                    grow(new_prefix, proj)

        grow((), [(i, 0) for i in range(len(sequences))])
        return sorted(results.items(), key=lambda kv: (-kv[1], len(kv[0]), kv[0]))

    @staticmethod
    def _contains_subsequence(sequence, pattern):
        it = iter(sequence)
        return all(item in it for item in pattern)

    @staticmethod
    def _token_cell(game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_notation(token)
        parsed = parse_xiangqi_notation(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    def build_opening_heatmap(self, game_type="gomoku", opening_moves=OPENING_MOVES,
                              min_support=2, max_length=3, top_n=5):
        """Mine high-frequency opening sequences and render ASCII heatmaps."""
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
        elif game_type == "xiangqi":
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
        else:
            raise ValueError(f"unsupported game type: {game_type}")

        games = [
            g["move_sequence"].split()
            for g in self.db.list_finished_games()
            if g["game_type"] == game_type
        ]
        games = [tokens for tokens in games if tokens]
        openings = [tuple(tokens[:opening_moves]) for tokens in games]
        patterns = [
            (pattern, support)
            for pattern, support in self.mine_frequent_sequences(openings, min_support, max_length)
            if len(pattern) >= 2
        ][:top_n]

        results = []
        for pattern, frequency in patterns:
            counts = [[0] * cols for _ in range(rows)]
            for tokens in games:
                opening = tokens[:opening_moves]
                if not self._contains_subsequence(opening, pattern):
                    continue
                for token in opening:
                    cell = self._token_cell(game_type, token)
                    if cell is not None:
                        counts[cell[0]][cell[1]] += 1
            results.append({
                "moveSequence": " ".join(pattern),
                "frequency": frequency,
                "asciiRepresentation": render_heatmap(counts, game_type),
            })
        return results

    # Export ---------------------------------------------------------------
    def export_csv(self, file_path, days=None, top_n=5):
        """Export analysis results to CSV with field description headers."""
        now = time.time()
        ranking = self.get_activity_ranking(days)
        stats = self.get_win_rate_statistics(period_type="weekly")
        heatmap = self.build_opening_heatmap(game_type="gomoku", top_n=top_n)

        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            fh.write("# 报告一：玩家活跃度排名（滑动窗口近N天对局频次，对应RFM模型Frequency指标）\n")
            fh.write("# 字段说明：rank=排名；player_name=玩家名称；battle_count_last_7_days=统计窗口内参与对局数\n")
            writer.writerow(["rank", "player_name", "battle_count_last_7_days"])
            for index, (name, count) in enumerate(ranking, 1):
                writer.writerow([index, name, count])
            fh.write("\n")

            fh.write("# 报告二：胜率统计（按游戏类型、周期、对手等级）\n")
            fh.write("# 字段说明：game_type=游戏类型(gomoku/xiangqi)；period_type=周期类型(weekly/monthly)；"
                     "period=周期标识；opponent_level=对手等级(beginner新手/intermediate进阶/advanced高手)；"
                     "player_name=玩家名称；games=对局数；win_rate=胜率(0-1)\n")
            writer.writerow(["game_type", "period_type", "period", "opponent_level",
                             "player_name", "games", "win_rate"])
            for s in stats:
                writer.writerow([s["gameType"], s["periodType"], s["period"], s["opponentLevel"],
                                 s["playerName"], s["games"], s["winRate"]])
            fh.write("\n")

            fh.write("# 报告三：高频开局序列（序列模式挖掘）\n")
            fh.write("# 字段说明：move_sequence=高频开局走法序列（空格分隔）；frequency=包含该序列的对局数\n")
            writer.writerow(["move_sequence", "frequency"])
            for item in heatmap:
                writer.writerow([item["moveSequence"], item["frequency"]])

        return {
            "reportId": uuid.uuid4().hex,
            "format": "CSV",
            "filePath": os.path.abspath(file_path),
            "generatedAt": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
        }
