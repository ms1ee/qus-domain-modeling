"""Interactive battle loop shared by Gomoku and Chinese Chess."""

HELP_TEXT = """指令说明：
  <走法>         五子棋示例：H8（列A-O，行1-15）；象棋示例：h2e2（列a-i，行0-9，0为黑方底线）
  undo / 悔棋    撤销上一步（仅限最后一步）
  resign / 认输  当前行棋方认输
  tip / 提示     象棋提示（对局至少进行10步后可用）
  exit / 退出    暂存对局并返回主菜单，可在“继续对局”中恢复
  help / 帮助    显示本帮助"""


def run_battle(game):
    """Run the interactive loop for one battle. Returns 'finished' or 'suspended'."""
    print(f"\n===== 对局 #{game.game_id} 开始 =====")
    while True:
        print()
        print(game.render())
        if game.finished:
            print(game.result_text())
            return "finished"
        print(f"当前回合：{game.current_player.name}（{game.side_name()}）")
        raw = input("请输入走法或指令（help 查看帮助）: ").strip()
        if not raw:
            continue
        command = raw.lower()
        if command in ("help", "帮助"):
            print(HELP_TEXT)
            continue
        if command in ("undo", "悔棋"):
            _, msg = game.undo_last_move()
        elif command in ("resign", "认输", "forfeit"):
            _, msg = game.forfeit()
        elif command in ("tip", "提示"):
            if hasattr(game, "get_tip"):
                _, msg = game.get_tip()
            else:
                msg = "当前棋类不支持提示"
        elif command in ("exit", "退出", "暂停", "save"):
            game.suspend()
            print("对局已暂存，可在【继续对局】中恢复。")
            return "suspended"
        else:
            _, msg = game.play_text(raw)
        print(msg)
