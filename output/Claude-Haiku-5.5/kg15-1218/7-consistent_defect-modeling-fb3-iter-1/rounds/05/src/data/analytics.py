"""Data analysis center: activity ranking, win rates, opening heatmaps and sequence mining."""

import datetime
import re
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass

from data.database import player_key
from data.exporter import render_heatmap

SECONDS_PER_DAY = 86400

GRID_SPECS = {
    "gomoku": {
        "rows": 15,
        "cols": 15,
        "labels": "ABCDEFGHIJKLMNO",
        "row_labels": [str(i) for i in range(1, 16)],
        "title": "五子棋",
    },
    "xiangqi": {
        "rows": 10,
        "cols": 9,
        "labels": "abcdefghi",
        "row_labels": [str(i) for i in range(10)],
        "title": "中国象棋",
    },
}

_GOMOKU_RE = re.compile(r"^([A-Oa-o])(\d{1,2})$")
_XIANGQI_RE = re.compile(r"^([a-iA-I])(\d)\s*-?\s*([a-iA-I])(\d)$")
PERIODS = ("weekly", "monthly")


@dataclass
class SequencePattern:
    moveSequence: str
    frequency: int


def normalize_position(position):
    return str(position).strip().rstrip("!")


def position_to_cell(game_type, position):
    """Convert a stored position into (row, col). Xiangqi uses the destination square."""
    text = normalize_position(position)
    spec = GRID_SPECS[game_type]
    if game_type == "gomoku":
        match = _GOMOKU_RE.match(text)
        if not match:
            return None
        col = spec["labels"].index(match.group(1).upper())
        row = int(match.group(2)) - 1
    else:
        match = _XIANGQI_RE.match(text)
        if not match:
            return None
        col = spec["labels"].index(match.group(3).lower())
        row = int(match.group(4))
    if 0 <= row < spec["rows"]:
        return (row, col)
    return None


def _to_timestamp(value):
    if isinstance(value, datetime.datetime):
        return value.timestamp()
    return float(value)


class AnalyticsCenter:
    """Computes statistics from stored battle data."""

    def __init__(self, db_manager, clock=None):
        self.db = db_manager
        self._clock = clock

    def _now(self):
        # Resolve the clock at call time so patched/updated time sources are honoured.
        if self._clock is not None:
            return _to_timestamp(self._clock())
        return float(time.time())

    def _names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _levels(self):
        return {row["player_id"]: row["level"] for row in self.db.list_players()}

    # ----- activity -----
    def get_activity_ranking(self, days=7):
        """Sliding-window frequency ranking of players over the last `days` days."""
        now = self._now()
        cutoff = now - days * SECONDS_PER_DAY
        window = deque()
        counts = Counter()
        for game in self.db.list_games_in_chronological_order():
            start = game["start_time"]
            if start is None:
                continue
            if start > now:
                break
            if start < cutoff:
                continue
            window.append(game)
            counts[game["player1_id"]] += 1
            counts[game["player2_id"]] += 1
            while window and window[0]["start_time"] < cutoff:
                old = window.popleft()
                counts[old["player1_id"]] -= 1
                counts[old["player2_id"]] -= 1
        names = self._names()
        ranking = [(names.get(pid, pid), count) for pid, count in counts.items() if count > 0]
        ranking.sort(key=lambda item: (-item[1], item[0]))
        return ranking

    # ----- win rates -----
    def _player_games(self, player_id, game_type=None):
        key = player_key(player_id)
        return [
            game
            for game in self.db.list_finished_games(game_type)
            if key in (game["player1_id"], game["player2_id"])
        ]

    def get_games_played(self, player_id, game_type=None):
        return len(self._player_games(player_id, game_type))

    def get_win_rate(self, player_id, game_type=None):
        key = player_key(player_id)
        games = self._player_games(key, game_type)
        if not games:
            return 0.0
        wins = sum(1 for game in games if game["winner_id"] == key)
        return wins / len(games)

    def get_win_rate_by_period(self, player_id, period="weekly", game_type=None):
        if period not in PERIODS:
            raise ValueError("period 必须为 weekly 或 monthly")
        key = player_key(player_id)
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(key, game_type):
            moment = datetime.datetime.fromtimestamp(game["end_time"] or game["start_time"])
            if period == "monthly":
                bucket = f"{moment.year}-{moment.month:02d}"
            else:
                year, week, _ = moment.isocalendar()
                bucket = f"{year}-W{week:02d}"
            buckets[bucket][1] += 1
            if game["winner_id"] == key:
                buckets[bucket][0] += 1
        return [(name, wins / total, total) for name, (wins, total) in sorted(buckets.items())]

    def get_win_rate_by_opponent_level(self, player_id, game_type=None):
        key = player_key(player_id)
        levels = self._levels()
        buckets = defaultdict(lambda: [0, 0])
        for game in self._player_games(key, game_type):
            opponent = game["player2_id"] if game["player1_id"] == key else game["player1_id"]
            level = levels.get(opponent, 1)
            buckets[level][1] += 1
            if game["winner_id"] == key:
                buckets[level][0] += 1
        return [(level, wins / total, total) for level, (wins, total) in sorted(buckets.items())]

    # ----- opening heatmap -----
    def get_opening_heatmap(self, game_type):
        """Count every move played per square. Returns (counts dict, ASCII heatmap text)."""
        spec = GRID_SPECS[game_type]
        counts = Counter()
        for move in self.db.get_all_moves(game_type):
            cell = position_to_cell(game_type, move["position"])
            if cell is not None:
                counts[cell] += 1
        counts_dict = dict(counts)
        text = render_heatmap(
            counts_dict,
            spec["rows"],
            spec["cols"],
            spec["row_labels"],
            list(spec["labels"]),
            title=f"{spec['title']} 开局热力图（每局每一步落点统计）",
        )
        return counts_dict, text

    # ----- sequence mining -----
    def mine_sequence_patterns(self, game_type=None, min_support=2, max_len=3,
                               opening_len=12, top_n=20):
        """Level-wise frequent contiguous move-sequence mining (SPMF-style, Apriori pruning)."""
        per_game = defaultdict(list)
        for row in self.db.get_all_moves(game_type):
            per_game[row["game_id"]].append(normalize_position(row["position"]))
        sequences = [seq[:opening_len] for seq in per_game.values() if seq]
        if not sequences:
            return []

        results = {}
        support = Counter()
        for seq in sequences:
            support.update(set(seq))
        frequent = {(item,): count for item, count in support.items() if count >= min_support}
        results.update(frequent)

        for length in range(2, max_len + 1):
            if not frequent:
                break
            support = Counter()
            for seq in sequences:
                seen = set()
                for start in range(len(seq) - length + 1):
                    window = tuple(seq[start:start + length])
                    if window[:-1] in frequent and window[1:] in frequent:
                        seen.add(window)
                support.update(seen)
            frequent = {window: count for window, count in support.items() if count >= min_support}
            results.update(frequent)

        patterns = [
            SequencePattern(" ".join(seq), count)
            for seq, count in results.items()
            if len(seq) >= 2
        ]
        patterns.sort(key=lambda p: (-p.frequency, -len(p.moveSequence.split()), p.moveSequence))
        return patterns[:top_n]
