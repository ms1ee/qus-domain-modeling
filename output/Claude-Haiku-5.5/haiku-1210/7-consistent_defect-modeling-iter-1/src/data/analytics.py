"""Data analysis centre: activity ranking, win rates, opening heatmap and sequence pattern mining."""

import re
import time
from collections import Counter
from datetime import datetime

SECONDS_PER_DAY = 86400
HEAT_LEVELS = ".:-=+*#%@"
GOMOKU_BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
NOTATION_RE = re.compile(r"^([A-O])(\d{1,2})$")


class AnalyticsCenter:
    """Computes statistics from stored battle records."""

    def __init__(self, db_manager, analysis_window_days=7):
        self.db_manager = db_manager
        self.analysis_window_days = analysis_window_days
        self.generated_at = time.time()

    # ----------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Sliding-window frequency ranking: battles started within the last `days` days.

        Returns a list of (player name, battle count) sorted by count descending.
        """
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        games = self.db_manager.list_games_since(window_start)
        counter = Counter()
        for game in games:
            counter[game["player1_id"]] += 1
            counter[game["player2_id"]] += 1
        names = self.db_manager.get_player_names()
        ranking = [(names.get(pid, pid), count) for pid, count in counter.items()]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ------------------------------------------------------------ win rates
    def _participations(self, game_type=None):
        for game in self.db_manager.list_finished_games(game_type):
            p1, p2 = game["player1_id"], game["player2_id"]
            for me, opponent in ((p1, p2), (p2, p1)):
                yield {
                    "player_id": me,
                    "opponent_id": opponent,
                    "game_type": game["game_type"],
                    "start_time": game["start_time"],
                    "won": game["victory_result"] == me,
                }

    def get_win_rate(self, player_id, game_type=None):
        total = 0
        wins = 0
        for record in self._participations(game_type):
            if record["player_id"] == player_id:
                total += 1
                if record["won"]:
                    wins += 1
        return wins / total if total else 0.0

    def get_win_rate_by_period(self, period_type="monthly", game_type=None, player_id=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        pattern = "%Y-W%W" if period_type == "weekly" else "%Y-%m"
        buckets = {}
        for record in self._participations(game_type):
            if player_id and record["player_id"] != player_id:
                continue
            period = datetime.fromtimestamp(record["start_time"]).strftime(pattern)
            key = (record["player_id"], record["game_type"], period)
            stats = buckets.setdefault(key, [0, 0])
            stats[0] += 1
            stats[1] += int(record["won"])
        rows = []
        for (pid, gtype, period), (games, wins) in sorted(buckets.items()):
            rows.append({
                "player_id": pid,
                "game_type": gtype,
                "period_type": period_type,
                "period_value": period,
                "games": games,
                "wins": wins,
                "win_rate": round(wins / games, 4),
            })
        return rows

    def get_win_rate_by_opponent_level(self, player_id=None, game_type=None):
        levels = {int(p["player_id"] and 0) or 0: 0}  # placeholder replaced below
        levels = {p["player_id"]: int(p["level"]) for p in self.db_manager.list_players()}
        buckets = {}
        for record in self._participations(game_type):
            if player_id and record["player_id"] != player_id:
                continue
            label = f"Lv{levels.get(record['opponent_id'], 1)}"
            key = (record["player_id"], record["game_type"], label)
            stats = buckets.setdefault(key, [0, 0])
            stats[0] += 1
            stats[1] += int(record["won"])
        rows = []
        for (pid, gtype, label), (games, wins) in sorted(buckets.items()):
            rows.append({
                "player_id": pid,
                "game_type": gtype,
                "opponent_level": label,
                "games": games,
                "wins": wins,
                "win_rate": round(wins / games, 4),
            })
        return rows

    # ------------------------------------------------------ opening heatmap
    def get_opening_heatmap(self, game_type="gomoku", board_size=GOMOKU_BOARD_SIZE):
        """Counts every move played in all finished games of the given type."""
        counts = [[0] * board_size for _ in range(board_size)]
        total = 0
        for game in self.db_manager.list_finished_games(game_type):
            total += 1
            for token in (game["key_move_sequence"] or "").split():
                match = NOTATION_RE.match(token)
                if not match:
                    continue
                col = COLUMN_LETTERS.index(match.group(1))
                row = int(match.group(2)) - 1
                if 0 <= row < board_size and 0 <= col < board_size:
                    counts[row][col] += 1
        return {
            "game_type": game_type,
            "board_size": board_size,
            "total_games_analyzed": total,
            "counts": counts,
        }

    def render_heatmap(self, heatmap):
        counts = heatmap["counts"]
        size = heatmap["board_size"]
        peak = max((max(row) for row in counts), default=0)
        levels = len(HEAT_LEVELS)
        lines = [
            f"开局热力图 ({heatmap['game_type']})  已分析对局: {heatmap['total_games_analyzed']}",
            "   " + " ".join(COLUMN_LETTERS[:size]),
        ]
        for r in range(size):
            cells = []
            for c in range(size):
                value = counts[r][c]
                if value == 0 or peak == 0:
                    cells.append(HEAT_LEVELS[0])
                else:
                    index = 1 + min(levels - 2, int(value * (levels - 2) / peak))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{r + 1:>2} " + " ".join(cells))
        lines.append(f"图例: '{HEAT_LEVELS[0]}' 无走子, '{HEAT_LEVELS[-1]}' 最高频, 最高次数 = {peak}")
        return "\n".join(lines)

    # ------------------------------------------------- sequence pattern mining
    def mine_sequence_patterns(self, game_type="gomoku", min_support=2, max_length=3,
                               max_moves=10, top_k=20):
        """SPMF-style frequent sequential pattern mining over the opening moves of each game.

        Support is the number of games in which a contiguous move subsequence occurs.
        """
        support = Counter()
        for game in self.db_manager.list_finished_games(game_type):
            tokens = (game["key_move_sequence"] or "").split()[:max_moves]
            seen = set()
            for length in range(2, max_length + 1):
                for start in range(len(tokens) - length + 1):
                    seen.add(tuple(tokens[start:start + length]))
            support.update(seen)
        patterns = [
            {
                "sequence": " -> ".join(seq),
                "support": count,
                "algorithm": "SPMF-style contiguous sequential pattern mining",
            }
            for seq, count in support.items()
            if count >= min_support
        ]
        patterns.sort(key=lambda p: (-p["support"], -p["sequence"].count("->"), p["sequence"]))
        return patterns[:top_k]
