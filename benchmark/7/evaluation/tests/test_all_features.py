import pytest
import sys
import os
import time

# Add project root directory to Python path to import modules from src
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../src')))

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager, Player
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

# --- Fixtures ---

@pytest.fixture
def db_manager():
    """Provide a clean, memory-based database instance and close it after testing."""
    db = DatabaseManager(db_path=':memory:')
    yield db
    db.close()

@pytest.fixture
def player_manager(db_manager):
    """Provide a player manager instance."""
    return PlayerManager(db_manager)

@pytest.fixture
def analytics_center(db_manager):
    """Provide a data analysis center instance."""
    return AnalyticsCenter(db_manager)

@pytest.fixture
def config_manager():
    """Provide a configuration manager instance."""
    return ConfigManager()

# --- Test Cases ---

def test_player_count_limit(player_manager):
    """
    Test metric 2.1.5: Player profile quantity limit.
    Verify that the system correctly limits the number of players to 10.
    """
    for i in range(10):
        assert player_manager.create_player(f"Player_{i}") is not None, f"Failed to create player {i}"

    # Try to create the 11th player, expected to fail
    assert player_manager.create_player("Player_11") is None, "Should not be able to create the 11th player"

def test_gomoku_duplicate_move(db_manager, config_manager):
    """
    Test metric 2.2.2c: Reject duplicate moves in Gomoku.
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")
    game = GomokuGame(player1, player2, db_manager, config_manager)

    # Parse position
    position = game._parse_position("H8")
    assert position is not None, "H8 should be a valid coordinate"
    row, col = position
    # First move should succeed
    assert game._is_valid_move(row, col) is True, "First move should be successful"
    game.board.place_piece(row, col, '●')

    # Duplicate move at the same position should fail
    assert game._is_valid_move(row, col) is False, "Duplicate move should be rejected"

def test_gomoku_win_conditions(db_manager, config_manager):
    """
    Test metric 2.2.3: Gomoku five-in-a-row endgame determination in all directions.
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")

    # 1. Test horizontal win
    game = GomokuGame(player1, player2, db_manager, config_manager)
    for i in range(4):
        game.board.place_piece(0, i, '●') # P1
        game.board.place_piece(1, i, '○') # P2
    game.board.place_piece(0, 4, '●') # P1 winning move
    assert game._check_win(0, 4) is True, "Horizontal win condition failed"

    # 2. Test vertical win
    game = GomokuGame(player1, player2, db_manager, config_manager)
    for i in range(4):
        game.board.place_piece(i, 0, '●') # P1
        game.board.place_piece(i, 1, '○') # P2
    game.board.place_piece(4, 0, '●') # P1 winning move
    assert game._check_win(4, 0) is True, "Vertical win condition failed"

    # 3. Test positive diagonal win (\)
    game = GomokuGame(player1, player2, db_manager, config_manager)
    for i in range(4):
        game.board.place_piece(i, i, '●') # P1
        game.board.place_piece(i+1, i, '○') # P2
    game.board.place_piece(4, 4, '●') # P1 winning move
    assert game._check_win(4, 4) is True, "Positive diagonal win condition failed"

    # 4. Test negative diagonal win (/)
    game = GomokuGame(player1, player2, db_manager, config_manager)
    for i in range(4):
        game.board.place_piece(i, 4-i, '●') # P1
        game.board.place_piece(i+1, 4-i, '○') # P2
    game.board.place_piece(4, 0, '●') # P1 winning move
    assert game._check_win(4, 0) is True, "Negative diagonal win condition failed"

    # 5. Four in a row is not a win (PRD 2.2: five-in-a-row endgame)
    game = GomokuGame(player1, player2, db_manager, config_manager)
    for i in range(4):
        game.board.place_piece(5, i, '●')
    assert not game._check_win(5, 3), "Four in a row must not be a win"

def test_xiangqi_horse_move(db_manager, config_manager):
    """
    Test metric 2.3.2a: Chinese Chess - Horse movement (L-shape, blocking leg).
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")
    game = XiangqiGame(player1, player2, db_manager, config_manager)

    # Horse at (9, 1) - Red horse
    # Legal move to (7, 2)
    assert game._is_valid_move(9, 1, 7, 2) is True, "Horse L-shape move should be valid"
    # Place a piece at (8, 1) to block the leg
    game.board.place_piece(8, 1, 'p')
    assert game._is_valid_move(9, 1, 7, 2) is False, "Horse move should be blocked (blocking leg)"

def test_xiangqi_elephant_move(db_manager, config_manager):
    """
    Test metric 2.3.2b: Chinese Chess - Elephant movement (2x2 diagonal, blocking eye).
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")
    game = XiangqiGame(player1, player2, db_manager, config_manager)

    # Elephant at (9, 2) - Red elephant
    # Legal move to (7, 0)
    assert game._is_valid_move(9, 2, 7, 0) is True, "Elephant 2x2 diagonal move should be valid"
    # Place a piece at (8, 1) to block the eye
    game.board.place_piece(8, 1, 'p')
    assert game._is_valid_move(9, 2, 7, 0) is False, "Elephant move should be blocked (blocking eye)"

def test_xiangqi_cannon_move(db_manager, config_manager):
    """
    Test metric 2.3.2c: Chinese Chess - Cannon movement (move, jumping over one piece to capture).
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")
    game = XiangqiGame(player1, player2, db_manager, config_manager)

    # Cannon at (7, 1) - Red cannon
    # Move to empty spot (7, 5)
    assert game._is_valid_move(7, 1, 7, 5) is True, "Cannon move to empty spot should be valid"
    # Place a piece at (7, 4) (cannon mount)
    game.board.place_piece(7, 4, 'p')
    # Place an enemy piece at (7, 7)
    game.board.place_piece(7, 7, 'r')
    # Cannon capture
    assert game._is_valid_move(7, 1, 7, 7) is True, "Cannon capture (jumping over one piece) should be valid"
    # Without cannon mount, cannot capture
    game.board.place_piece(7, 4, None)
    assert game._is_valid_move(7, 1, 7, 7) is False, "Cannon capture without a mount should be invalid"

def test_xiangqi_generals_facing(db_manager, config_manager):
    """
    Test metric 2.3.3: Chinese Chess - Generals cannot face each other rule.
    """
    player1 = Player(1, "PlayerA")
    player2 = Player(2, "PlayerB")
    game = XiangqiGame(player1, player2, db_manager, config_manager)

    # Clear the board, manually set up generals facing scenario
    game.board.grid = [[None for _ in range(9)] for _ in range(10)]
    game.board.place_piece(0, 4, 'k') # Black general
    game.board.place_piece(9, 4, 'K') # Red general
    # Try to move red general causing it to face black general
    assert game._is_valid_move(9, 4, 8, 4) is False, "Generals facing each other should be an invalid move"
    # Place a piece in between
    game.board.place_piece(5, 4, 'p')
    # Now the move should be legal
    assert game._is_valid_move(9, 4, 8, 4) is True, "Move should be valid when a piece is between generals"

def _record_games(db_manager, player_manager):
    """
    Match data for metrics 2.5.2, 2.5.3a, 2.5.3b (test plan):
    within the last 7 days PlayerA plays 3 matches (Gomoku 1W1L, Chinese Chess 1W),
    PlayerB 2, PlayerC 1. Three older matches (8 days ago, PlayerB vs PlayerC)
    are outside the 7-day window.
    """
    a = player_manager.create_player("PlayerA").player_id
    b = player_manager.create_player("PlayerB").player_id
    c = player_manager.create_player("PlayerC").player_id

    now = time.time()
    old = now - 8 * 24 * 60 * 60
    games = [
        ("gomoku", a, b, now - 300, a),
        ("gomoku", a, c, now - 200, c),
        ("xiangqi", a, b, now - 100, a),
        ("gomoku", b, c, old - 300, b),
        ("gomoku", b, c, old - 200, c),
        ("gomoku", b, c, old - 100, b),
    ]
    for game_type, p1, p2, start, winner in games:
        game_id = db_manager.create_game_record(game_type, p1, p2, start)
        db_manager.finish_game(game_id, winner, start + 60, 10, [])
    return a, b, c


def _is_rate(value, expected):
    # win rate as a percentage (66.67, 67) or a fraction (0.6667, 0.67); PRD does not fix scale or precision
    return value == pytest.approx(expected, abs=0.5) or value == pytest.approx(expected / 100, abs=0.005)


def test_activity_ranking(db_manager, analytics_center, player_manager):
    """
    Test metric 2.5.2: 7-day match frequency ranking.
    """
    _record_games(db_manager, player_manager)
    ranking = analytics_center.get_activity_ranking(days=7)
    ranking = [(name, count) for name, count in ranking if count > 0]
    assert [name for name, _ in ranking] == ["PlayerA", "PlayerB", "PlayerC"], f"Wrong ranking: {ranking}"
    assert [count for _, count in ranking] == [3, 2, 1], f"Wrong match counts: {ranking}"


def test_win_rate_overall(db_manager, analytics_center, player_manager):
    """
    Test metric 2.5.3a: overall win rate.
    """
    a, _, _ = _record_games(db_manager, player_manager)
    rate = analytics_center.get_win_rate(a)
    assert _is_rate(rate, 200 / 3), f"PlayerA overall win rate should be 66.67%, got {rate}"


def test_win_rate_by_game_type(db_manager, analytics_center, player_manager):
    """
    Test metric 2.5.3b: win rate filtered by game type.
    """
    a, _, _ = _record_games(db_manager, player_manager)
    gomoku = analytics_center.get_win_rate(a, game_type="gomoku")
    xiangqi = analytics_center.get_win_rate(a, game_type="xiangqi")
    assert _is_rate(gomoku, 50.0), f"PlayerA Gomoku win rate should be 50%, got {gomoku}"
    assert _is_rate(xiangqi, 100.0), f"PlayerA Chinese Chess win rate should be 100%, got {xiangqi}"


def test_heatmap_generation(db_manager, analytics_center, player_manager):
    """
    Test metric 2.5.4: Opening heatmap data statistics.
    Three Gomoku matches open at H8 (test plan). A fourth match opens elsewhere.
    The late move J10 (6th move) is played in all four matches, so it is the most
    frequent move overall but not an opening move.
    """
    a = player_manager.create_player("PlayerA").player_id
    b = player_manager.create_player("PlayerB").player_id
    now = time.time()
    sequences = [
        ["H8", "A1", "B2", "C3", "D4", "J10"],
        ["H8", "E5", "F6", "G7", "A2", "J10"],
        ["H8", "B3", "C4", "D5", "E6", "J10"],
        ["G7", "A3", "B4", "C5", "D6", "J10"],
    ]
    for i, moves in enumerate(sequences):
        game_id = db_manager.create_game_record("gomoku", a, b, now - 100 * (i + 1))
        db_manager.finish_game(game_id, a, now - 100 * i, len(moves), moves)
    heatmap = analytics_center.get_heatmap("gomoku")
    counts = {str(k).strip().upper(): v for k, v in heatmap.items()}
    hottest = max(counts, key=counts.get)
    assert hottest == "H8", f"H8 should be the hottest opening move, got {hottest}: {counts}"
    assert counts["H8"] == 3, f"H8 should be counted 3 times, got {counts['H8']}"
