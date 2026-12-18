"""Data analysis center: activity window ranking, win rates, sequence mining,
opening heatmap and CSV export."""

import csv
import os
import time
from collections import Counter, defaultdict

DAY_SECONDS = 86400
OPPONENT_LEVEL_DIVISOR = 5
MAX_LEVEL = 10
BOARD_SIZE = 15
COLUMN_LETTERS = "ABCDEFGHIJKLMNO"
HEAT_SHADES = ".:-=+*#%@"


class AnalyticsCenter:
    """Read-only analytics over the battle database."""

    def __init__(self, db_manager):
        self.db = db_manager

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def level_of(finished_count):
        """Player level derived from number of finished battles."""
        return min(MAX_LEVEL, 1 + finished_count // OPPONENT_LEVEL_DIVISOR)

    def _games(self, game_type=None):
        sql = "SELECT * FROM games WHERE status != 'abandoned'"
        params = []
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.query(sql + " ORDER BY start_time, game_id", params)

    def _finished_games_for(self, player_id, game_type=None):
        sql = ("SELECT * FROM games WHERE status = 'finished' "
               "AND (player1_id = ? OR player2_id = ?)")
        params = [player_id, player_id]
        if game_type is not None:
            sql += " AND game_type = ?"
            params.append(game_type)
        return self.db.query(sql + " ORDER BY start_time, game_id", params)

    @staticmethod
    def _label(game_type, token):
        parts = token.split(",")
        if len(parts) == 2:  # gomoku: row,col
            row, col = int(parts[0]), int(parts[1])
            return f"{COLUMN_LETTERS[col]}{row + 1}"
        fr, fc, tr, tc = (int(x) for x in parts)  # xiangqi: fr,fc,tr,tc
        return f"{fc}{fr}>{tc}{tr}"

    # ------------------------------------------------------- activity ranking
    def get_activity_ranking(self, days=7, now=None):
        """Battle-frequency ranking over the last `days` days.

        Uses a sliding window over daily buckets (ages measured from `now`).
        Returns a list of (player name, battle count) sorted by count descending.
        """
        if days < 1:
            raise ValueError("days must be >= 1")
        now = time.time() if now is None else now
        rows = self.db.query(
            """SELECT g.start_time,
                      COALESCE(p1.name, '已删除玩家') AS n1,
                      COALESCE(p2.name, '已删除玩家') AS n2
               FROM games g
               LEFT JOIN players p1 ON p1.player_id = g.player1_id
               LEFT JOIN players p2 ON p2.player_id = g.player2_id
               WHERE g.status != 'abandoned' AND g.start_time <= ?""",
            (now,),
        )
        if not rows:
            return []
        buckets = defaultdict(Counter)
        max_age = 0
        for r in rows:
            age = int((now - r["start_time"]) // DAY_SECONDS)
            max_age = max(max_age, age)
            buckets[age][r["n1"]] += 1
            buckets[age][r["n2"]] += 1
        window = Counter()
        # Slide from the oldest bucket towards the present.
        for k in range(max_age, -1, -1):
            window.update(buckets.get(k, Counter()))
            if k + days <= max_age:
                window.subtract(buckets.get(k + days, Counter()))
        ranking = [(name, cnt) for name, cnt in window.items() if cnt > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # --------------------------------------------------------------- win rates
    def get_win_rate(self, player_id, game_type=None):
        games = self._finished_games_for(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == player_id)
        return wins / len(games)

    def get_games_count(self, player_id, game_type=None):
        return len(self._finished_games_for(player_id, game_type))

    def get_win_rate_by_period(self, player_id, period="week", game_type=None):
        """Returns list of (period label, games, win_rate). period: 'week' | 'month'."""
        fmt = {"week": "%Y-W%W", "month": "%Y-%m"}.get(period)
        if fmt is None:
            raise ValueError("period must be 'week' or 'month'")
        stats = defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            label = time.strftime(fmt, time.localtime(g["start_time"]))
            stats[label][0] += 1
            if g["winner_id"] == player_id:
                stats[label][1] += 1
        return [(label, n, wins / n) for label, (n, wins) in sorted(stats.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Returns list of (opponent level, games, win_rate)."""
        finished_counts = Counter()
        for g in self.db.query(
            "SELECT player1_id, player2_id FROM games WHERE status = 'finished'"
        ):
            finished_counts[g["player1_id"]] += 1
            finished_counts[g["player2_id"]] += 1
        stats = defaultdict(lambda: [0, 0])
        for g in self._finished_games_for(player_id, game_type):
            opp = g["player2_id"] if g["player1_id"] == player_id else g["player1_id"]
            level = self.level_of(finished_counts[opp])
            stats[level][0] += 1
            if g["winner_id"] == player_id:
                stats[level][1] += 1
        return [(lvl, n, wins / n) for lvl, (n, wins) in sorted(stats.items())]

    # ------------------------------------------------------ opening heatmap
    def get_opening_heatmap(self, game_type="gomoku"):
        """Counts every move played on each point across all gomoku battles."""
        grid = [[0] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        for g in self._games(game_type):
            for token in g["move_sequence"].split():
                parts = token.split(",")
                if len(parts) != 2:
                    continue
                r, c = int(parts[0]), int(parts[1])
                if 0 <= r < BOARD_SIZE and 0 <= c < BOARD_SIZE:
                    grid[r][c] += 1
        return grid

    @staticmethod
    def _shade(value, peak):
        if value <= 0 or peak <= 0:
            return HEAT_SHADES[0]
        idx = 1 + round((value / peak) * (len(HEAT_SHADES) - 2))
        return HEAT_SHADES[min(idx, len(HEAT_SHADES) - 1)]

    def render_heatmap(self, grid):
        """Renders the move-count grid as an ASCII heatmap string."""
        peak = max((max(row) for row in grid), default=0)
        width = len(grid[0]) if grid else 0
        lines = [
            "Opening Heatmap (gomoku): moves played per point",
            "Legend: '.'=0  ':' '-' '=' '+' '*' '#' '%' '@' = increasing frequency",
            "    " + " ".join(COLUMN_LETTERS[:width]),
        ]
        for r, row in enumerate(grid):
            cells = [self._shade(v, peak) for v in row]
            lines.append(f"{r + 1:>3} " + " ".join(cells))
        return "\n".join(lines)

    # ------------------------------------------------- sequence pattern mining
    def mine_move_patterns(self, game_type="gomoku", min_support=2, max_length=3, top_n=20):
        """Frequent move sub-sequences (length >= 2) via PrefixSpan.

        Returns list of (pattern tuple of move labels, support) sorted by support.
        """
        sequences = []
        for g in self._games(game_type):
            tokens = g["move_sequence"].split()
            if tokens:
                sequences.append(tuple(self._label(game_type, t) for t in tokens))
        if not sequences:
            return []
        patterns = self._prefixspan(sequences, max(1, min_support), max_length)
        patterns = [(p, s) for p, s in patterns if len(p) >= 2]
        patterns.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        return patterns[:top_n]

    @staticmethod
    def _prefixspan(sequences, min_support, max_length):
        results = []

        def mine(prefix, projected):
            candidates = {}
            for seq_idx, pos in projected:
                seq = sequences[seq_idx]
                seen = set()
                for j in range(pos, len(seq)):
                    item = seq[j]
                    if item in seen:
                        continue
                    seen.add(item)
                    candidates.setdefault(item, []).append((seq_idx, j + 1))
            for item, proj in candidates.items():
                if len(proj) < min_support:
                    continue
                pattern = prefix + (item,)
                results.append((pattern, len(proj)))
                if len(pattern) < max_length:
                    mine(pattern, proj)

        mine((), [(i, 0) for i in range(len(sequences))])
        return results

    # ------------------------------------------------------------- CSV export
    @staticmethod
    def export_csv(file_path, title, columns, rows, descriptions):
        parent = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(parent, exist_ok=True)
        with open(file_path, "w", newline="", encoding="utf-8") as fh:
            fh.write(f"# {title}\n")
            fh.write("# Field descriptions:\n")
            for col in columns:
                fh.write(f"# {col}: {descriptions.get(col, '')}\n")
            writer = csv.writer(fh)
            writer.writerow(columns)
            writer.writerows(rows)
        return file_path

    def export_activity_ranking(self, file_path, days=7):
        ranking = self.get_activity_ranking(days)
        rows = [(i, name, count) for i, (name, count) in enumerate(ranking, 1)]
        return self.export_csv(
            file_path,
            f"Player activity ranking (last {days} days, sliding window)",
            ["rank", "player_name", "battle_count"],
            rows,
            {
                "rank": "Position in the ranking, 1 is most active",
                "player_name": "Player display name",
                "battle_count": f"Number of battles in the last {days} days",
            },
        )

    def export_win_rates(self, file_path, game_type=None):
        rows = []
        for p in self.db.list_players():
            games = self.get_games_count(p["player_id"], game_type)
            rate = self.get_win_rate(p["player_id"], game_type)
            wins = round(rate * games)
            rows.append((p["player_id"], p["name"], games, wins, f"{rate:.4f}"))
        return self.export_csv(
            file_path,
            f"Win rate statistics (game type: {game_type or 'all'})",
            ["player_id", "player_name", "finished_games", "wins", "win_rate"],
            rows,
            {
                "player_id": "Unique player identifier",
                "player_name": "Player display name",
                "finished_games": "Number of finished battles",
                "wins": "Number of battles won",
                "win_rate": "Wins divided by finished battles (0-1)",
            },
        )

    def export_move_patterns(self, file_path, game_type="gomoku"):
        patterns = self.mine_move_patterns(game_type)
        rows = [(" -> ".join(p), s, len(p)) for p, s in patterns]
        return self.export_csv(
            file_path,
            f"Frequent move sequences ({game_type}, PrefixSpan)",
            ["sequence", "support", "length"],
            rows,
            {
                "sequence": "Ordered moves forming the pattern",
                "support": "Number of battles containing the pattern",
                "length": "Number of moves in the pattern",
            },
        )

    def export_heatmap(self, file_path, game_type="gomoku"):
        grid = self.get_opening_heatmap(game_type)
        rows = []
        for r, row in enumerate(grid):
            for c, value in enumerate(row):
                rows.append((f"{COLUMN_LETTERS[c]}{r + 1}", r + 1, COLUMN_LETTERS[c], value))
        return self.export_csv(
            file_path,
            f"Opening heatmap ({game_type}): moves per point",
            ["position", "row", "column", "moves"],
            rows,
            {
                "position": "Board point label, e.g. H8",
                "row": "Row number, 1-15 from top",
                "column": "Column letter, A-O from left",
                "moves": "Total number of moves played on this point",
            },
        )
