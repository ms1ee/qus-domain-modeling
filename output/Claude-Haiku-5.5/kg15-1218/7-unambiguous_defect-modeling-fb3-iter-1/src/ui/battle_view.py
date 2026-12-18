"""Interactive battle loop shared by Gomoku and Chinese Chess."""
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from ui.console import read_line, confirm

GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
SAVE_COMMANDS = ("save", "pause", "暂停", "保存退出")
HELP_COMMANDS = ("help", "?", "帮助")
FORFEIT_COMMANDS = ("forfeit", "resign", "认输")
UNDO_COMMANDS = ("undo", "悔棋")
TIP_COMMANDS = ("tip", "提示")

HELP_TEXT = """可用指令：
  落子/走棋：五子棋输入坐标如 A10（列 A-O，行 1-15）；象棋输入「起点+终点」如 b2e2（列 a-i，行 0-9）
  悔棋 / undo：撤销上一步（仅五子棋）
  提示 / tip：极小极大算法建议走法（仅象棋，第 10 手起）
  认输 / forfeit：认输并结束对局
  暂停 / save：保存进度并返回主菜单，之后可在「继续对局」中恢复
  help：显示本帮助"""


def create_game(game_type, player1, player2, db_manager, config_manager):
    if game_type == "gomoku":
        return GomokuGame(player1, player2, db_manager, config_manager)
    if game_type == "xiangqi":
        return XiangqiGame(player1, player2, db_manager, config_manager)
    raise ValueError(f"unsupported game type: {game_type}")


def _print_board(game):
    print(game.render())
    if not game.finished:
        print(f"当前回合：{game.current_player().name}（{game.side_description(game.current_side)}）")


def _print_result(game):
    if game.winner_side:
        winner = game.get_player(game.winner_side)
        print(f"对局结束：{winner.name} 获胜！")
    else:
        print("对局结束：平局。")


def run_battle(game):
    """Run the battle loop. Progress is always persisted when the loop exits abnormally."""
    label = GAME_LABELS.get(game.GAME_TYPE, game.GAME_TYPE)
    try:
        if game.game_id is None:
            game.start()
        print(f"\n===== {label} 对局 =====")
        print(f"玩家1（先手）：{game.player1.name}    玩家2（后手）：{game.player2.name}")
        print(f"输入 help 查看指令。")
        _print_board(game)
        while not game.finished:
            text = read_line(f"[第{len(game.moves) + 1}手] {game.current_player().name}> ").strip()
            if not text:
                continue
            command = text.lower()
            if command in SAVE_COMMANDS:
                game.flush()
                print("对局进度已保存，可在「继续对局」中恢复。")
                return
            if command in HELP_COMMANDS:
                print(HELP_TEXT)
                continue
            if command in FORFEIT_COMMANDS:
                if not confirm("确认认输吗？(y/n): "):
                    continue
                _, message = game.forfeit()
                print(message)
                break
            show_board = False
            if command in UNDO_COMMANDS:
                if isinstance(game, GomokuGame):
                    ok, message = game.undo()
                else:
                    ok, message = False, "该棋种不支持悔棋。"
                show_board = ok
            elif command in TIP_COMMANDS:
                if isinstance(game, XiangqiGame):
                    message = game.get_tip()
                else:
                    message = "该棋种不提供提示功能。"
            else:
                ok, message = game.play(text)
                show_board = ok
            print(message)
            if show_board:
                _print_board(game)
        _print_result(game)
    finally:
        if game.game_id is not None and not game.finished:
            game.flush()
