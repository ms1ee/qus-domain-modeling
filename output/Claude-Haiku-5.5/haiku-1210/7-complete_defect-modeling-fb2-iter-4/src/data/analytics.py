"""Data analysis center: activity ranking, win rates, opening pattern mining,
ASCII opening heatmaps and CSV export."""

import csv
import datetime
import math
import os
import time

from data.database import DatabaseManager
from game.gomoku import COLUMN_LETTERS, GOMOKU_SIZE, parse_gomoku_notation
from game.xiangqi import FILE_LETTERS, XIANGQI_COLS, XIANGQI_ROWS, parse_xiangqi_move

SECONDS_PER_DAY = 86400
HEAT_ZERO = "."
HEAT_LEVELS = ":-=+*#%@"
MAX_SKILL_LEVEL = 10
GAMES_PER_LEVEL = 5


class AnalyticsCenter:
    """Read-only analytics over the battle database."""

    def __init__(self, db_manager):
        self.db_manager = db_manager

    # ----- identity helpers -----
    def _identity_set(self, player):
        """All identifiers that may refer to the same player: ID, name and the
        resolved stored player_id."""
        identities = set()
        if hasattr(player, "player_id"):
            identities.add(player.player_id)
            identities.add(getattr(player, "name", None))
            player = player.player_id
        identities.add(player)
        by_id = self.db_manager.get_player(player)
        if by_id is not None:
            identities.add(by_id["player_id"])
            identities.add(by_id["name"])
        by_name = self.db_manager.get_player_by_name(player)
        if by_name is not None:
            identities.add(by_name["player_id"])
            identities.add(by_name["name"])
        identities.discard(None)
        return identities

    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db_manager.list_players()}

    def _display_name(self, identifier, names):
        if identifier in names:
            return names[identifier]
        return identifier

    # ----- player activity (sliding window, RFM "Frequency" style) -----
    def get_activity_ranking_entries(self, days=7, now=None):
        """Rank players by battle count inside the sliding window [now - days, now].
        Only players with at least one battle in the window are listed."""
        if days <= 0:
            raise ValueError("days must be positive")
        now = time.time() if now is None else now
        window_start = now - days * SECONDS_PER_DAY
        names = self._names()
        counts = {}
        for record in self.db_manager.list_games(since=window_start):
            if record["start_time"] > now:
                continue
            for player_id in (record["player1_id"], record["player2_id"]):
                counts[player_id] = counts.get(player_id, 0) + 1
        ordered = sorted(
            counts.items(),
            key=lambda item: (-item[1], self._display_name(item[0], names)),
        )
        return [
            {
                "rank": index,
                "player_id": player_id,
                "name": self._display_name(player_id, names),
                "battle_count": count,
            }
            for index, (player_id, count) in enumerate(ordered, start=1)
        ]

    def get_activity_ranking(self, days=7, now=None):
        """Return a list of (player name, battle count) ordered by frequency."""
        return [(e["name"], e["battle_count"])
                for e in self.get_activity_ranking_entries(days, now)]

    # ----- win rates -----
    def _player_games(self, player, game_type=None):
        """Finished battles the player took part in, optionally filtered by game type."""
        identities = self._identity_set(player)
        all_games = self.db_manager.list_games(
            status=DatabaseManager.STATUS_FINISHED, game_type=game_type)
        games = [g for g in all_games
                 if g["player1_id"] in identities or g["player2_id"] in identities]
        return games, identities

    def _finished_counts(self):
        counts = {}
        for record in self.db_manager.list_games(status=DatabaseManager.STATUS_FINISHED):
            for player_id in (record["player1_id"], record["player2_id"]):
                counts[player_id] = counts.get(player_id, 0) + 1
        return counts

    def skill_level(self, player_id):
        """Derive a 1..10 skill level from the number of finished battles."""
        identities = self._identity_set(player_id)
        finished = sum(self._finished_counts().get(i, 0) for i in identities)
        return min(MAX_SKILL_LEVEL, 1 + finished // GAMES_PER_LEVEL)

    def get_win_rate(self, player_id, game_type=None):
        games, identities = self._player_games(player_id, game_type)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] in identities)
        return wins / len(games)

    @staticmethod
    def _period_label(timestamp, period_type):
        moment = datetime.datetime.fromtimestamp(timestamp)
        if period_type == "weekly":
            iso_year, iso_week, _ = moment.isocalendar()
            return f"{iso_year}-W{iso_week:02d}"
        return moment.strftime("%Y-%m")

    def get_win_rate_by_period(self, player_id, period_type="monthly", game_type=None):
        """Return {period label: win rate} grouped by ISO week or calendar month."""
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        games, identities = self._player_games(player_id, game_type)
        buckets = {}
        for game in games:
            timestamp = game["end_time"] or game["start_time"]
            label = self._period_label(timestamp, period_type)
            wins, total = buckets.get(label, (0, 0))
            won = 1 if game["winner_id"] in identities else 0
            buckets[label] = (wins + won, total + 1)
        return {label: wins / total for label, (wins, total) in sorted(buckets.items())}

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        """Return {opponent level: win rate} for the player's finished battles."""
        counts = self._finished_counts()
        games, identities = self._player_games(player_id, game_type)
        buckets = {}
        for game in games:
            opponent = (game["player2_id"] if game["player1_id"] in identities
                        else game["player1_id"])
            level = min(MAX_SKILL_LEVEL, 1 + counts.get(opponent, 0) // GAMES_PER_LEVEL)
            wins, total = buckets.get(level, (0, 0))
            won = 1 if game["winner_id"] in identities else 0
            buckets[level] = (wins + won, total + 1)
        return {level: wins / total for level, (wins, total) in sorted(buckets.items())}

    # ----- opening behaviour analysis -----
    @staticmethod
    def _check_game_type(game_type):
        if game_type not in DatabaseManager.GAME_TYPES:
            raise ValueError(f"unsupported game type: {game_type}")

    def _opening_sequences(self, game_type, opening_moves):
        sequences = []
        for record in self.db_manager.list_games(game_type=game_type):
            tokens = record["move_sequence"].split()[:opening_moves]
            if tokens:
                sequences.append(tokens)
        return sequences

    def get_opening_patterns(self, game_type, min_support=0.3, max_len=4, opening_moves=10):
        """Mine frequent opening move sequences with PrefixSpan (sequential pattern mining)."""
        self._check_game_type(game_type)
        sequences = self._opening_sequences(game_type, opening_moves)
        if not sequences:
            return []
        min_count = max(1, math.ceil(min_support * len(sequences)))
        raw = self._prefixspan(sequences, min_count, max_len)
        patterns = [
            {
                "sequence": " ".join(pattern),
                "frequency": count,
                "support": round(count / len(sequences), 4),
            }
            for pattern, count in raw if len(pattern) >= 2
        ]
        patterns.sort(key=lambda item: (-item["frequency"], item["sequence"]))
        return patterns

    @staticmethod
    def _prefixspan(sequences, min_count, max_len):
        """PrefixSpan: pattern-growth sequential pattern mining over item sequences."""
        results = []

        def mine(prefix, projected):
            if len(prefix) >= max_len:
                return
            occurrences = {}
            for seq_index, position in projected:
                sequence = sequences[seq_index]
                seen = set()
                for j in range(position, len(sequence)):
                    item = sequence[j]
                    if item in seen:
                        continue
                    seen.add(item)
                    occurrences.setdefault(item, []).append((seq_index, j + 1))
            for item in sorted(occurrences):
                projection = occurrences[item]
                count = len({seq_index for seq_index, _ in projection})
                if count >= min_count:
                    pattern = prefix + [item]
                    results.append((pattern, count))
                    mine(pattern, projection)

        mine([], [(index, 0) for index in range(len(sequences))])
        return results

    @staticmethod
    def _locate(game_type, token):
        if game_type == "gomoku":
            return parse_gomoku_notation(token)
        parsed = parse_xiangqi_move(token)
        if parsed is None:
            return None
        return parsed[2], parsed[3]

    def get_opening_heatmap(self, game_type, opening_moves=10):
        """Build an ASCII heatmap of how often each point is played in the openings."""
        self._check_game_type(game_type)
        if game_type == "gomoku":
            rows, cols = GOMOKU_SIZE, GOMOKU_SIZE
            row_labels = [str(i + 1) for i in range(rows)]
            col_labels = list(COLUMN_LETTERS[:cols])
        else:
            rows, cols = XIANGQI_ROWS, XIANGQI_COLS
            row_labels = [str(i) for i in range(rows)]
            col_labels = list(FILE_LETTERS[:cols])
        counts = [[0] * cols for _ in range(rows)]
        for record in self.db_manager.list_games(game_type=game_type):
            for token in record["move_sequence"].split()[:opening_moves]:
                position = self._locate(game_type, token)
                if position is None:
                    continue
                r, c = position
                if 0 <= r < rows and 0 <= c < cols:
                    counts[r][c] += 1
        return {
            "gameType": game_type,
            "asciiRepresentation": self._render_heatmap(counts, row_labels, col_labels),
        }

    @staticmethod
    def _render_heatmap(counts, row_labels, col_labels):
        max_count = max((max(row) for row in counts), default=0)
        lines = ["   " + " ".join(col_labels)]
        for r, row in enumerate(counts):
            cells = []
            for value in row:
                if value == 0 or max_count == 0:
                    cells.append(HEAT_ZERO)
                else:
                    index = min(len(HEAT_LEVELS) - 1,
                                value * len(HEAT_LEVELS) // (max_count + 1))
                    cells.append(HEAT_LEVELS[index])
            lines.append(f"{row_labels[r]:>2} " + " ".join(cells))
        lines.append(f"图例: '.'=0次  ':'→'@' 次数递增  '@'=最高频({max_count}次)")
        return "\n".join(lines)

    # ----- CSV export -----
    @staticmethod
    def _write_csv(path, title, fields, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow([f"# {title}"])
            for name, description in fields:
                writer.writerow([f"# field: {name}", description])
            writer.writerow([name for name, _ in fields])
            writer.writerows(rows)
        return path

    def export_activity_ranking(self, path, days=7, now=None):
        entries = self.get_activity_ranking_entries(days, now)
        rows = [[e["rank"], e["player_id"], e["name"], e["battle_count"]] for e in entries]
        fields = [
            ("rank", "排名"),
            ("player_id", "玩家ID"),
            ("name", "玩家名称"),
            ("battle_count", f"近{days}天对局次数（滑动窗口统计）"),
        ]
        return self._write_csv(path, f"近{days}天对局活跃度排名", fields, rows)

    def export_win_rate(self, player_id, path, period_type="monthly", game_type=None):
        rates = self.get_win_rate_by_period(player_id, period_type, game_type)
        rows = [[label, f"{rate:.4f}"] for label, rate in rates.items()]
        fields = [
            ("period", "统计时间段（周：ISO周，月：年-月）"),
            ("win_rate", "胜率（0-1之间的小数）"),
        ]
        return self._write_csv(path, f"玩家 {player_id} 按{period_type}胜率统计", fields, rows)

    def export_opening_patterns(self, game_type, path, min_support=0.3, max_len=4, opening_moves=10):
        patterns = self.get_opening_patterns(game_type, min_support, max_len, opening_moves)
        rows = [[p["sequence"], p["frequency"], f"{p['support']:.4f}"] for p in patterns]
        fields = [
            ("sequence", "高频开局走法序列"),
            ("frequency", "出现的对局次数"),
            ("support", "支持度（出现对局数 / 总对局数）"),
        ]
        return self._write_csv(path, f"{game_type} 高频开局序列", fields, rows)
