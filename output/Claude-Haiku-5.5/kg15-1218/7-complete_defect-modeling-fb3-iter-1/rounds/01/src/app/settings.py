"""System configuration module: player management, display style and data reset."""
from utils.config import DISPLAY_STYLE_NAMES, DISPLAY_STYLES

SETTINGS_MENU = """
--- 系统配置 ---
1. 玩家管理
2. 设置棋盘显示样式
3. 清空所有数据（恢复默认状态）
0. 返回"""


class SettingsMenu:
    def __init__(self, app):
        self.app = app

    def run(self):
        while True:
            print(SETTINGS_MENU)
            choice = input("请输入功能编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._set_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入错误：请输入 0-3 之间的编号。")

    def _manage_players(self):
        while True:
            players = self.app.players.list_players()
            print("\n当前玩家:")
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ")
                player = self.app.players.create_player(name)
                if player is None:
                    print("错误：名称为空、超过20个字符或已存在。")
                else:
                    print(f"已创建玩家：{player.name}")
            elif choice == "2":
                index = input("请输入要删除的玩家编号: ").strip()
                if not index.isdigit() or not (1 <= int(index) <= len(players)):
                    print("输入错误：编号无效。")
                    continue
                player = players[int(index) - 1]
                if self.app.players.delete_player(player.player_id):
                    print(f"已删除玩家：{player.name}")
                else:
                    print("删除失败。")
            else:
                print("输入错误：请输入 0-2 之间的编号。")

    def _set_display_style(self):
        print("1. 紧凑  2. 标准  3. 展开")
        choice = input("请选择显示样式: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        style = mapping.get(choice)
        if style is None or style not in DISPLAY_STYLES:
            print("输入错误：请输入 1-3。")
            return
        self.app.config.set_display_style(style)
        print(f"棋盘显示样式已设置为：{DISPLAY_STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = input("此操作将删除所有对局、玩家与日志数据，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.app.db.clear_all()
        self.app.config.reset_to_defaults()
        print("所有数据已清空，系统已恢复默认状态。")
