"""Interactive command loops for playing Gomoku and Xiangqi in the terminal."""
from game.gomoku import BLACK
from game.xiangqi import RED

GOMOKU_HELP = "坐标落子(如 H8) | undo 悔棋 | forfeit 认输 | quit 保存并返回"
XIANGQI_HELP = "走子(如 e3e4) | tip 提示 | resign 认输 | quit 保存并返回"


def run_gomoku(game):
    print("\n五子棋对局：%s(●黑) vs %s(○白)" % (game.player1.name, game.player2.name))
    while not game.finished:
        print("\n" + game.render())
        mover = game.current_player
        stone = "●黑" if game.piece_of[mover.player_id] == BLACK else "○白"
        print("轮到 %s（%s）  %s" % (mover.name, stone, GOMOKU_HELP))
        text = input("> ").strip()
        cmd = text.lower()
        if cmd in ("quit", "exit", "q"):
            game.save_progress()
            print("对局已保存，可通过『继续对局』恢复。")
            return
        if cmd == "undo":
            _, msg = game.undo()
        elif cmd == "forfeit":
            _, msg = game.forfeit(mover)
        else:
            _, msg = game.make_move(text)
        print(msg)
    print("\n" + game.render())
    if game.winner is not None:
        print("对局结束，胜者：%s" % game.winner.name)
    else:
        print("对局结束：平局。")


def run_xiangqi(game):
    print("\n中国象棋对局：%s(红方) vs %s(黑方)" % (game.player1.name, game.player2.name))
    while not game.finished:
        print("\n" + game.render())
        mover = game.current_player
        side = "红方" if game.current_color == RED else "黑方"
        print("轮到 %s（%s）  %s" % (mover.name, side, XIANGQI_HELP))
        text = input("> ").strip()
        cmd = text.lower()
        if cmd in ("quit", "exit", "q"):
            game.save_progress()
            print("对局已保存，可通过『继续对局』恢复。")
            return
        if cmd == "tip":
            print(game.tip())
            continue
        if cmd == "resign":
            _, msg = game.resign(mover)
        else:
            _, msg = game.make_move(text)
        print(msg)
    print("\n" + game.render())
    if game.winner is not None:
        print("对局结束，胜者：%s" % game.winner.name)
