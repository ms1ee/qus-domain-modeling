"""Main lobby: main menu, battle setup, history, player and system configuration screens."""
from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from utils.config import (
    ConfigManager,
    DEFAULT_DB_PATH,
    DISPLAY_STYLES,
    MIN_PLAYER_PROFILES,
    MAX_PLAYER_PROFILES_LIMIT,
)
from ui import battle_view, report_view
from ui.console import read_line, read_choice, confirm, print_table, format_timestamp

GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_LABELS = {"compact": "紧凑 (compact)", "standard": "标准 (standard)", "expanded": "扩展 (expanded)"}
STATUS_LABELS = {"in_progress": "进行中", "finished": "已结束"}


class Lobby:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.config = ConfigManager()
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.player_manager.max_profiles = self.config.max_player_profiles
        self.analytics = AnalyticsCenter(self.db)
        self._closed = False

    # ----- main flow -----
    def run(self):
        self._show_recovery_notice()
        while True:
            self._print_main_menu()
            choice = read_choice("请输入功能编号 [1-5]: ", ("1", "2", "3", "4", "5"))
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                report_view.run_analysis_center(self.analytics, self.db)
            else:
                print("正在退出系统...")
                return

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.config.mark_exit()
        finally:
            self.db.close()

    def _print_main_menu(self):
        print("\n==============================================")
        print("   棋类对战与数据统计系统 (Board Game Battle)")
        print("==============================================")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")

    def _show_recovery_notice(self):
        if self.config.last_exit_time is not None:
            print(f"上次退出时间：{self.config.last_exit_time.strftime('%Y-%m-%d %H:%M:%S')}")
        unfinished = self.db.list_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局（上次退出时已自动记录），可通过「继续对局」恢复。")

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_player_rows()}

    def _select_player(self, title, players):
        if not players:
            print("没有可选择的玩家。")
            return None
        while True:
            print(f"\n{title}:")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  0. 取消")
            value = read_line("请输入序号: ").strip()
            if value == "0":
                return None
            if value.isdigit() and 1 <= int(value) <= len(players):
                return players[int(value) - 1]
            print("输入错误，请输入列表中的序号。")

    # ----- start a new battle / system configuration -----
    def start_new_battle(self):
        print("\n=== 开始新对局 ===")
        print("1. 五子棋 (Gomoku)")
        print("2. 中国象棋 (Xiangqi)")
        print("3. 玩家管理")
        print("4. 显示设置")
        print("5. 清空系统数据")
        print("0. 返回主菜单")
        choice = read_choice("请选择 [0-5]: ", ("0", "1", "2", "3", "4", "5"))
        if choice == "1":
            self._start_battle("gomoku")
        elif choice == "2":
            self._start_battle("xiangqi")
        elif choice == "3":
            self.manage_players()
        elif choice == "4":
            self.configure_display()
        elif choice == "5":
            self.clear_all_data()

    def _start_battle(self, game_type):
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("至少需要 2 名玩家档案，请先在「玩家管理」中创建。")
            return
        player1 = self._select_player("请选择玩家1（先手）", players)
        if player1 is None:
            return
        others = [p for p in players if p.player_id != player1.player_id]
        player2 = self._select_player("请选择玩家2（后手）", others)
        if player2 is None:
            return
        game = battle_view.create_game(game_type, player1, player2, self.db, self.config)
        battle_view.run_battle(game)

    def continue_battle(self):
        rows = self.db.list_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        table = []
        for index, row in enumerate(rows, start=1):
            table.append([
                index,
                GAME_LABELS.get(row["game_type"], row["game_type"]),
                names.get(row["player1_id"], row["player1_id"]),
                names.get(row["player2_id"], row["player2_id"]),
                row["total_moves"],
                format_timestamp(row["start_time"]),
            ])
        print_table(["序号", "棋种", "玩家1(先手)", "玩家2(后手)", "已走手数", "开始时间"], table)
        value = read_line("请输入要继续的序号 (0 返回): ").strip()
        if value == "0":
            return
        if not value.isdigit() or not 1 <= int(value) <= len(rows):
            print("输入错误，请输入列表中的序号。")
            return
        row = rows[int(value) - 1]
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("该对局的玩家档案已被删除，无法继续。")
            return
        tokens = row["move_sequence"].split() if row["move_sequence"] else []
        game = battle_view.create_game(row["game_type"], player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], row["start_time"], tokens)
        except ValueError as error:
            print(f"恢复对局失败：{error}")
            return
        battle_view.run_battle(game)

    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        table = []
        for row in rows:
            winner = names.get(row["winner_id"], row["winner_id"]) if row["winner_id"] else "-"
            table.append([
                row["game_id"],
                GAME_LABELS.get(row["game_type"], row["game_type"]),
                names.get(row["player1_id"], row["player1_id"]),
                names.get(row["player2_id"], row["player2_id"]),
                format_timestamp(row["start_time"]),
                format_timestamp(row["end_time"]),
                row["total_moves"],
                winner,
                row["result"] or "-",
                STATUS_LABELS.get(row["status"], row["status"]),
                row["key_move_sequence"] or "-",
            ])
        print_table(
            ["编号", "棋种", "玩家1", "玩家2", "开始时间", "结束时间", "手数", "胜者", "结果", "状态", "关键走法"],
            table,
        )
        value = read_line("输入对局编号查看操作日志（直接回车返回）: ").strip()
        if not value:
            return
        if not value.isdigit():
            print("输入错误，请输入对局编号。")
            return
        logs = self.db.get_battle_logs(int(value))
        if not logs:
            print("未找到该对局的操作日志。")
            return
        print_table(
            ["时间", "操作", "内容"],
            [[format_timestamp(log["timestamp"]), log["operation_type"], log["content"]] for log in logs],
        )

    def manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n=== 玩家管理（已有 {len(players)} / 上限 {self.player_manager.max_profiles}） ===")
            if players:
                print_table(
                    ["序号", "玩家ID", "名称", "等级"],
                    [[i, p.player_id, p.name, p.level] for i, p in enumerate(players, start=1)],
                )
            else:
                print("暂无玩家档案。")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 设置最大档案数")
            print("0. 返回")
            choice = read_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
            if choice == "0":
                return
            if choice == "1":
                name = read_line("请输入玩家名称（1-12 个字符）: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称无效、已存在，或已达到档案数量上限。")
                else:
                    print(f"创建成功：{player.name}（ID: {player.player_id}）")
            elif choice == "2":
                target = self._select_player("请选择要删除的玩家", players)
                if target is None:
                    continue
                if confirm(f"确认删除玩家「{target.name}」吗？(y/n): "):
                    if self.player_manager.delete_player(target.player_id):
                        print("玩家已删除。")
                    else:
                        print("删除失败。")
            else:
                value = read_line(
                    f"请输入最大档案数 [{MIN_PLAYER_PROFILES}-{MAX_PLAYER_PROFILES_LIMIT}]: "
                ).strip()
                if value.isdigit() and self.config.set_max_player_profiles(int(value)):
                    self.player_manager.max_profiles = self.config.max_player_profiles
                    print(f"最大档案数已设置为 {self.config.max_player_profiles}。")
                else:
                    print("设置失败：请输入有效的数字。")

    def configure_display(self):
        print(f"\n当前显示样式：{STYLE_LABELS.get(self.config.display_style, self.config.display_style)}")
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = read_choice("请选择 [0-3]: ", ("0", "1", "2", "3"))
        if choice == "0":
            return
        style = list(DISPLAY_STYLES)[int(choice) - 1]
        if self.config.set_display_style(style):
            print(f"已切换为 {STYLE_LABELS[style]} 显示模式。")
        else:
            print("切换失败。")

    def clear_all_data(self):
        print("警告：此操作将删除所有玩家、对局、日志与快照数据，并恢复默认配置。")
        if not confirm("确认清空请输入 y 并回车（输入其它内容取消）: "):
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.player_manager.max_profiles = self.config.max_player_profiles
        print("系统数据已清空，配置已恢复为默认状态。")
