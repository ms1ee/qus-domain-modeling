"""Data analysis center: activity ranking, win rates, sequence mining, opening heatmap and CSV export."""

import csv
import datetime as dt
import os
import re
import time
from collections import Counter, deque
from dataclasses import dataclass

SECONDS_PER_DAY = 86400
COMPLETED_STATUSES = ("finished", "forfeited")
HEAT_CHARS = " .:-=+*#%@"
BOARD_SHAPES = {"gomoku": (15, 15), "xiangqi": (10, 9)}


@dataclass
class WinRateStatistic:
    gameType: str
    periodType: str
    periodStart: dt.date
    opponentLevel: str
    winCount: int
    totalGames: int
    winRate: float


@dataclass
class SequencePattern:
    patternId: str
    moveSequence: str
    support: int
    frequency: float


@dataclass
class OpeningHeatmap:
    heatmapId: str
    gameType: str
    generatedAt: dt.datetime
    asciiContent: str


class AnalyticsCenter:
    def __init__(self, db_manager):
        self.db = db_manager

    # ----- helpers -----
    def _player_names(self):
        return {p["player_id"]: p["name"] for p in self.db.list_players()}

    def _resolve_player_id(self, identifier):
        """Accept a player ID, a Player-like object, or a player name."""
        if hasattr(identifier, "player_id"):
            identifier = identifier.player_id
        if self.db.get_player(identifier) is not None:
            return identifier
        for player in self.db.list_players():
            if player["name"] == identifier:
                return player["player_id"]
        return identifier

    @staticmethod
    def _is_completed(game):
        return game["status"] in COMPLETED_STATUSES or game["end_time"] is not None

    def _participant_games(self, player_id, game_type=None, completed_only=True):
        result = []
        for game in self.db.list_games(game_type):
            if player_id not in (game["player1_id"], game["player2_id"]):
                continue
            if completed_only and not self._is_completed(game):
                continue
            result.append(game)
        return result

    def _opponent_levels(self):
        """Classify every player by completed-game experience."""
        counts = Counter()
        for game in self.db.list_games():
            if self._is_completed(game):
                counts[game["player1_id"]] += 1
                counts[game["player2_id"]] += 1
        levels = {}
        for pid, total in counts.items():
            if total < 5:
                levels[pid] = "novice"
            elif total < 20:
                levels[pid] = "intermediate"
            else:
                levels[pid] = "advanced"
        return levels

    @staticmethod
    def _expire(window, counts, boundary):
        while window and window[0][0] < boundary:
            _, pid = window.popleft()
            counts[pid] -= 1

    # ----- activity ranking (sliding window, RFM-style frequency) -----
    def get_activity_ranking(self, days):
        """Return [(player name, battle count)] for battles inside the last `days` days."""
        if days <= 0:
            raise ValueError("days must be positive")
        names = self._player_names()
        games = self.db.list_games()
        first_seen = {}
        events = []
        for game in games:
            for pid in (game["player1_id"], game["player2_id"]):
                first_seen.setdefault(pid, len(first_seen))
                events.append((game["start_time"], pid))
        events.sort()

        now = max([time.time()] + [ts for ts, _ in events])
        span = days * SECONDS_PER_DAY

        window = deque()
        counts = Counter()
        for ts, pid in events:
            window.append((ts, pid))
            counts[pid] += 1
            self._expire(window, counts, ts - span)
        self._expire(window, counts, now - span)

        active = [pid for pid in first_seen if counts[pid] > 0]
        active.sort(key=lambda pid: (-counts[pid], first_seen[pid]))
        return [(names.get(pid, pid), counts[pid]) for pid in active]

    # ----- win rates -----
    def get_win_rate(self, player_id, game_type=None):
        pid = self._resolve_player_id(player_id)
        games = self._participant_games(pid, game_type, completed_only=False)
        if not games:
            return 0.0
        wins = sum(1 for g in games if g["winner_id"] == pid)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period_type, game_type=None):
        if period_type not in ("weekly", "monthly"):
            raise ValueError("period_type must be 'weekly' or 'monthly'")
        pid = self._resolve_player_id(player_id)
        buckets = {}
        for game in self._participant_games(pid, game_type, completed_only=False):
            day = dt.datetime.fromtimestamp(game["start_time"]).date()
            if period_type == "weekly":
                start = day - dt.timedelta(days=day.weekday())
            else:
                start = day.replace(day=1)
            key = (game["game_type"], start)
            bucket = buckets.setdefault(key, [0, 0])
            bucket[1] += 1
            if game["winner_id"] == pid:
                bucket[0] += 1
        stats = []
        for (gtype, start), (wins, total) in sorted(buckets.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            stats.append(WinRateStatistic(gtype, period_type, start, "ALL", wins, total, wins / total))
        return stats

    def get_win_rate_by_opponent(self, player_id, game_type=None):
        pid = self._resolve_player_id(player_id)
        levels = self._opponent_levels()
        buckets = {}
        for game in self._participant_games(pid, game_type, completed_only=False):
            opponent = game["player2_id"] if game["player1_id"] == pid else game["player1_id"]
            level = levels.get(opponent, "novice")
            key = (game["game_type"], level)
            bucket = buckets.setdefault(key, [0, 0])
            bucket[1] += 1
            if game["winner_id"] == pid:
                bucket[0] += 1
        today = dt.date.today()
        stats = []
        for (gtype, level), (wins, total) in sorted(buckets.items()):
            stats.append(WinRateStatistic(gtype, "opponent", today, level, wins, total, wins / total))
        return stats

    # ----- sequence pattern mining (PrefixSpan-style, SPMF family) -----
    def mine_sequences(self, game_type, min_support=2, max_length=4, prefix_moves=12):
        sequences = []
        for game in self.db.list_games(game_type):
            if game["move_sequence"]:
                sequences.append(game["move_sequence"].split(";")[:prefix_moves])
        total = len(sequences)
        if total == 0:
            return []
        results = []
        self._prefix_span([], [(i, 0) for i in range(total)], sequences, min_support, max_length, results)
        results = [(seq, sup) for seq, sup in results if len(seq) >= 2]
        results.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
        patterns = []
        for index, (seq, support) in enumerate(results, 1):
            patterns.append(SequencePattern(
                patternId=f"{game_type}-P{index:03d}",
                moveSequence=";".join(seq),
                support=support,
                frequency=support / total,
            ))
        return patterns

    def _prefix_span(self, prefix, projections, sequences, min_support, max_length, results):
        item_projections = {}
        for sid, idx in projections:
            seq = sequences[sid]
            first_seen = {}
            for j in range(idx, len(seq)):
                first_seen.setdefault(seq[j], j)
            for item, j in first_seen.items():
                item_projections.setdefault(item, []).append((sid, j + 1))
        for item, projs in item_projections.items():
            support = len(projs)
            if support < min_support:
                continue
            new_prefix = prefix + [item]
            results.append((new_prefix, support))
            if len(new_prefix) < max_length:
                self._prefix_span(new_prefix, projs, sequences, min_support, max_length, results)

    # ----- opening heatmap -----
    @staticmethod
    def _token_cell(token, game_type):
        if game_type == "gomoku":
            match = re.fullmatch(r"([A-O])(\d{1,2})", token)
            if not match:
                return None
            return int(match.group(2)) - 1, ord(match.group(1)) - ord("A")
        match = re.fullmatch(r"[a-i]\d>([a-i])(\d)", token)
        if not match:
            return None
        return int(match.group(2)), ord(match.group(1)) - ord("a")

    def build_opening_heatmap(self, game_type, prefix_moves=10):
        if game_type not in BOARD_SHAPES:
            raise ValueError("unsupported game type")
        rows, cols = BOARD_SHAPES[game_type]
        counts = [[0] * cols for _ in range(rows)]
        for game in self.db.list_games(game_type):
            if not game["move_sequence"]:
                continue
            for token in game["move_sequence"].split(";")[:prefix_moves]:
                cell = self._token_cell(token, game_type)
                if cell and 0 <= cell[0] < rows and 0 <= cell[1] < cols:
                    counts[cell[0]][cell[1]] += 1
        peak = max(max(row) for row in counts)

        if game_type == "gomoku":
            labels = [chr(ord("A") + c) for c in range(cols)]
        else:
            labels = [chr(ord("a") + c) for c in range(cols)]
        lines = ["Opening Heatmap (first %d moves, %s)" % (prefix_moves, game_type)]
        lines.append("    " + " ".join(labels))
        levels = len(HEAT_CHARS) - 2
        for r in range(rows):
            cells = []
            for c in range(cols):
                count = counts[r][c]
                if count == 0 or peak == 0:
                    cells.append(HEAT_CHARS[0])
                else:
                    index = min(len(HEAT_CHARS) - 1, 1 + int(count * levels / peak))
                    cells.append(HEAT_CHARS[index])
            lines.append(f"{r + 1 if game_type == 'gomoku' else r:>3} " + " ".join(cells))
        lines.append(f"Legend: ' '=0  '@'=peak({peak})")
        return OpeningHeatmap(
            heatmapId=f"HM-{game_type}-{int(time.time())}",
            gameType=game_type,
            generatedAt=dt.datetime.now(),
            asciiContent="\n".join(lines),
        )

    # ----- CSV export -----
    @staticmethod
    def _write_csv(path, description, header, rows):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as handle:
            for line in description:
                handle.write("# " + line + "\n")
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        return path

    def export_ranking_csv(self, path, days):
        ranking = self.get_activity_ranking(days)
        rows = [(index, name, count) for index, (name, count) in enumerate(ranking, 1)]
        description = [
            "rank: ranking position by battle frequency (1 = most active)",
            "player_name: player display name",
            f"battle_count: number of battles in the last {days} days (sliding window)",
            f"generated_at: {dt.datetime.now().isoformat(timespec='seconds')}",
        ]
        return self._write_csv(path, description, ["rank", "player_name", "battle_count"], rows)

    def export_win_rate_csv(self, path, player_id, period_type, game_type=None):
        stats = self.get_win_rate_by_period(player_id, period_type, game_type)
        rows = [(s.gameType, s.periodType, s.periodStart.isoformat(), s.opponentLevel,
                 s.winCount, s.totalGames, round(s.winRate, 4)) for s in stats]
        description = [
            "game_type: gomoku or xiangqi",
            "period_type: weekly or monthly",
            "period_start: first day of the period",
            "opponent_level: ALL for period statistics",
            "win_count: number of wins in the period",
            "total_games: number of games in the period",
            "win_rate: win_count / total_games",
        ]
        header = ["game_type", "period_type", "period_start", "opponent_level",
                  "win_count", "total_games", "win_rate"]
        return self._write_csv(path, description, header, rows)

    def export_pattern_csv(self, path, game_type):
        patterns = self.mine_sequences(game_type)
        rows = [(p.patternId, p.moveSequence, p.support, round(p.frequency, 4)) for p in patterns]
        description = [
            "pattern_id: identifier of the mined sequence pattern",
            "move_sequence: ordered moves separated by ';'",
            "support: number of games containing the pattern",
            "frequency: support / number of games",
        ]
        return self._write_csv(path, description,
                               ["pattern_id", "move_sequence", "support", "frequency"], rows)
