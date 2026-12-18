"""Terminal interaction loop for a single battle."""

HELP_TEXT = {
    "gomoku": "输入坐标落子（如 H8）| u 悔棋 | t 提示 | f 认输 | p 暂停并保存退出",
    "xiangqi": "输入走法（如 b2b4 或 b2 b4）| u 悔棋 | t 提示 | f 认输 | p 暂停并保存退出",
}


def _read(input_func):
    try:
        return input_func("> ")
    except (EOFError, KeyboardInterrupt):
        return None


def run_battle(game, input_func=input, output=print):
    """Run the battle until it ends or the player pauses.

    Returns True when the game finished, False when paused/interrupted.
    """
    output(HELP_TEXT.get(game.GAME_TYPE, ""))
    while not game.is_finished:
        output(game.render())
        output(game.turn_description())
        raw = _read(input_func)
        if raw is None:
            game.pause()
            output("输入结束，对局已保存。")
            return False
        command = raw.strip()
        lowered = command.lower()
        if not command:
            output("请输入走法或命令。")
            continue
        if lowered in ("p", "pause"):
            game.pause()
            output("对局已暂停并保存，可通过“继续对局”恢复。")
            return False
        if lowered in ("u", "undo"):
            _, message = game.undo()
            output(message)
        elif lowered in ("f", "forfeit"):
            _, message = game.forfeit(game.current_color)
            output(message)
        elif lowered in ("t", "tip"):
            output(game.tip())
        else:
            ok, message = game.make_move(command)
            output(message if ok else f"输入无效：{message}")
    output(game.render())
    output(game.result_text())
    return True
