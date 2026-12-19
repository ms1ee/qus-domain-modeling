"""Interactive console loop for a running battle."""

HELP_TEXTS = {
    "gomoku": (
        "操作说明：\n"
        "  坐标落子（如 H8，列 A-O，行 1-15）\n"
        "  u  撤销上一步    f  认输    q  保存并返回主菜单    h  帮助"
    ),
    "xiangqi": (
        "操作说明：\n"
        "  走法（如 b2-e2，列 a-i，行 0-9）\n"
        "  u  撤销上一步    t  提示（后期）    f  认输    q  保存并返回主菜单    h  帮助"
    ),
}


def run_battle(game, input_func=input, output_func=print):
    """Drive a battle until it finishes or the player leaves to the menu."""
    if game.game_id is None:
        game.start()
    output_func(HELP_TEXTS.get(game.GAME_TYPE, ""))
    while True:
        output_func(game.render())
        if game.finished:
            output_func(f"对局结束，结果：{game.winner_name()}")
            return
        prompt = f"[{game.side_label(game.current_side)}] {game.current_player().name} 请输入: "
        try:
            raw = input_func(prompt)
        except (EOFError, KeyboardInterrupt):
            game.save_progress()
            output_func("\n对局已保存，可通过【继续对局】恢复。")
            return

        command = raw.strip()
        if not command:
            continue
        lowered = command.lower()
        if lowered == "q":
            game.save_progress()
            output_func("对局已保存并返回主菜单。")
            return
        if lowered in ("h", "help"):
            output_func(HELP_TEXTS.get(game.GAME_TYPE, ""))
            continue

        if lowered == "u":
            ok, message = game.undo()
        elif lowered == "f":
            ok, message = game.forfeit()
        elif lowered == "t":
            if hasattr(game, "suggest_tip"):
                ok, message = True, game.suggest_tip()
            else:
                ok, message = False, "该棋类不提供提示功能"
        else:
            ok, message = game.apply_move_text(command)

        if message:
            output_func(message if ok else f"错误：{message}")
        elif not ok:
            output_func("错误：操作失败")
