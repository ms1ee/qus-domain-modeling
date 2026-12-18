"""System configuration menu: player profiles, board style, and data reset."""
from app.ui import read_choice, read_text
from utils.config import BOARD_STYLES

CONFIG_MENU = (
    "\n========== 系统配置 ==========\n"
    "  1. 查看玩家档案\n"
    "  2. 新建玩家档案\n"
    "  3. 删除玩家档案\n"
    "  4. 切换棋盘显示样式 (compact/standard/expanded)\n"
    "  5. 清空所有系统数据\n"
    "  0. 返回主菜单\n"
    "=============================="
)


class ConfigMenu:
    def __init__(self, db_manager, player_manager, config_manager, console):
        self.db = db_manager
        self.pm = player_manager
        self.config = config_manager
        self.console = console

    def run(self):
        while True:
            self.console.print(CONFIG_MENU)
            choice = read_choice(self.console, "请选择 (0-5): ", ["0", "1", "2", "3", "4", "5"])
            if choice == "0":
                self.config.save()
                return
            if choice == "1":
                self._list_profiles()
            elif choice == "2":
                self._create_profile()
            elif choice == "3":
                self._delete_profile()
            elif choice == "4":
                self._switch_style()
            elif choice == "5":
                self._clear_all()

    def _list_profiles(self):
        players = self.pm.list_players()
        self.console.print(f"当前玩家档案数：{len(players)}")
        for p in players:
            self.console.print(f"  ID {p.player_id}: {p.name}")
        if len(players) > self.config.max_player_profiles:
            self.console.print(
                f"注意：档案数已超过默认上限 {self.config.max_player_profiles}，"
                "新建仍然允许。"
            )

    def _create_profile(self):
        name = read_text(self.console, "请输入新玩家名称: ")
        player = self.pm.create_player(name)
        if player is None:
            self.console.print("创建失败：名称为空或已存在。")
        else:
            self.console.print(f"已创建玩家 {player.name}（ID {player.player_id}）")

    def _delete_profile(self):
        raw = read_text(self.console, "请输入要删除的玩家 ID: ")
        if not raw.isdigit():
            self.console.print("玩家 ID 无效。")
            return
        if self.pm.delete_player(int(raw)):
            self.console.print("玩家档案已删除（历史对局记录保留）。")
        else:
            self.console.print("未找到该玩家。")

    def _switch_style(self):
        self.console.print("可选样式：" + " / ".join(BOARD_STYLES))
        style = read_text(self.console, "请输入样式名称: ")
        if self.config.set_board_style(style):
            self.console.print(f"棋盘样式已切换为 {style}。")
        else:
            self.console.print("样式名称无效。")

    def _clear_all(self):
        confirm = read_text(self.console, "此操作将删除所有对局与玩家数据，输入 YES 确认: ")
        if confirm != "YES":
            self.console.print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.config.save()
        self.console.print("所有系统数据已清空，配置已恢复默认。")
