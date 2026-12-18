"""Game lobby: main menu, player management, battle flows, history and analysis center."""
from datetime import datetime

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_DISPLAY_STYLES

MENU_OPTIONS = [
    "Start New Battle",
    "Continue Battle",
    "View Historical Data",
    "Data Analysis Center",
    "Exit System",
]
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def ask_number(prompt, low, high):
    """Ask until the user enters an integer in [low, high]."""
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and low <= int(raw) <= high:
            return int(raw)
        print(f"输入错误：请输入 {low} 到 {high} 之间的数字。")


class GameLobby:
    def __init__(self, db_manager, config_manager):
        self.menu_options = list(MENU_OPTIONS)
        self.db = db_manager
        self.config = config_manager
        self.player_manager = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)
        self.last_exit_state = self.config.last_exit_state

    # ----- main loop -----
    def run(self):
        self._report_unfinished()
        while True:
            self._show_main_menu()
            choice = ask_number("请输入功能编号: ", 1, len(self.menu_options))
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                break
        self._record_exit_state()
        print("感谢使用，再见！")

    def _show_main_menu(self):
        print("\n==============================")
        print("  棋类对战与数据统计系统")
        print("==============================")
        for index, option in enumerate(self.menu_options, start=1):
            print(f"  {index}. {option}")
        print("==============================")

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局（可能由于上次异常退出或存档）。"
                  "可通过 'Continue Battle' 继续。")
        elif self.last_exit_state:
            print("系统状态已恢复。")

    def _record_exit_state(self):
        count = len(self.db.get_unfinished_games())
        state = f"unfinished:{count}" if count else "clean"
        self.config.set_last_exit_state(state)
        self.last_exit_state = state

    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    # ----- battles -----
    def start_new_battle(self):
        while True:
            print("\n----- Start New Battle -----")
            print("1. 五子棋 (Gomoku)")
            print("2. 中国象棋 (Chinese Chess)")
            print("3. 玩家与系统设置")
            print("0. 返回主菜单")
            choice = ask_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 3:
                self.system_settings()
                continue
            player1, player2 = self._select_two_players()
            if player1 is None or player2 is None:
                continue
            if choice == 1:
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            game.start()
            result = game.play()
            if result == "finished":
                print("对局已结束，战绩已保存。")
            else:
                print("对局已存档，可通过 Continue Battle 继续。")
            return

    def _select_two_players(self):
        first = self._select_player("请选择【1号玩家】（五子棋黑子 / 象棋红方）")
        if first is None:
            return None, None
        second = self._select_player("请选择【2号玩家】（五子棋白子 / 象棋黑方）",
                                     exclude=first.player_id)
        if second is None:
            return None, None
        return first, second

    def _select_player(self, title, exclude=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}")
            if not players:
                print("  （暂无玩家档案）")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("  n. 新建玩家    0. 取消")
            raw = input("请输入玩家ID或操作: ").strip().lower()
            if raw == "0":
                return None
            if raw == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                print(f"已创建玩家 [{player.player_id}] {player.name}")
                return player
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("不存在该玩家ID，请重新输入。")
                    continue
                if exclude is not None and player.player_id == exclude:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入错误：请输入玩家ID、n 或 0。")

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._name_map()
        print("\n----- 未完成的对局 -----")
        for index, row in enumerate(rows, start=1):
            print(f"{index}. #{row['game_id']} {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')} "
                  f"开始于 {format_time(row['start_time'])} 已走 {row['total_moves']} 步")
        print("0. 返回")
        choice = ask_number("请选择要继续的对局编号: ", 0, len(rows))
        if choice == 0:
            return
        self._resume_game(rows[choice - 1])

    def _resume_game(self, row):
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        tokens = row["move_sequence"].split()
        if row["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.resume(row["game_id"], tokens, row["start_time"])
        print(f"已恢复对局 #{row['game_id']}，共回放 {len(tokens)} 步。")
        if game.status == "finished":
            print("该对局已在恢复过程中结束，结果已保存。")
            return
        result = game.play()
        if result == "finished":
            print("对局已结束，战绩已保存。")
        else:
            print("对局已存档，可通过 Continue Battle 继续。")

    # ----- history -----
    def view_history(self):
        rows = self.db.list_games()
        if not rows:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n----- 历史对局记录 -----")
        for row in rows:
            winner = names.get(row["winner_id"], "-") if row["winner_id"] is not None else "-"
            sequence = row["move_sequence"]
            key_moves = " ".join(sequence.split()[:5]) + (" ..." if len(sequence.split()) > 5 else "")
            print(f"#{row['game_id']} | {GAME_NAMES.get(row['game_type'], row['game_type'])} | "
                  f"{names.get(row['player1_id'], '?')} vs {names.get(row['player2_id'], '?')} | "
                  f"开始 {format_time(row['start_time'])} | 结束 {format_time(row['end_time'])} | "
                  f"步数 {row['total_moves']} | 胜者 {winner} | 状态 {row['status']} | "
                  f"关键走法 {key_moves or '-'}")
        input("按回车返回主菜单...")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n----- Data Analysis Center -----")
            print("1. 7日对局活跃度排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 开局热力图（ASCII）")
            print("4. 高频走法序列挖掘")
            print("5. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = ask_number("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._show_patterns()
            elif choice == 5:
                self._export_menu()

    def _pick_game_type(self, allow_all=False):
        print("1. 五子棋  2. 中国象棋" + ("  0. 全部" if allow_all else ""))
        low = 0 if allow_all else 1
        choice = ask_number("请选择游戏类型: ", low, 2)
        if choice == 0:
            return None
        return "gomoku" if choice == 1 else "xiangqi"

    def _pick_existing_player(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家档案，请先在系统设置中创建玩家。")
            return None
        for player in players:
            print(f"  [{player.player_id}] {player.name}")
        raw = input("请输入玩家ID（0取消）: ").strip()
        if not raw.isdigit():
            print("输入错误：请输入玩家ID。")
            return None
        player = self.player_manager.get_player(int(raw))
        if player is None:
            print("不存在该玩家ID。")
        return player

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n排名  玩家          7日对局数")
        for index, (name, count) in enumerate(ranking, start=1):
            print(f"{index:>4}  {name:<12}  {count}")

    def _show_win_rate(self):
        player = self._pick_existing_player()
        if player is None:
            return
        game_type = self._pick_game_type(allow_all=True)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"总胜率: {rate:.2%}")
        period = "weekly" if ask_number("统计周期 1.周 2.月: ", 1, 2) == 1 else "monthly"
        by_period = self.analytics.get_win_rate_by_period(player.player_id, game_type, period)
        print(f"按{'周' if period == 'weekly' else '月'}统计:")
        for key, value in by_period.items():
            print(f"  {key}: {value:.2%}")
        by_level = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"high": "高", "medium": "中", "low": "低", "unrated": "未评级"}
        print("按对手水平统计:")
        for key, value in by_level.items():
            print(f"  {level_names.get(key, key)}: {value:.2%}")

    def _show_heatmap(self):
        game_type = self._pick_game_type()
        print(self.analytics.render_heatmap(game_type))

    def _show_patterns(self):
        game_type = self._pick_game_type()
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=2, max_length=3)
        if not patterns:
            print("未发现满足支持度条件的高频走法序列（需要更多对局数据）。")
            return
        print("\n序列 | 出现局数")
        for sequence, support in patterns:
            print(f"{sequence} | {support}")

    def _export_menu(self):
        print("1. 活跃度排行  2. 胜率统计  3. 开局热力图  4. 高频走法序列")
        choice = ask_number("请选择导出内容: ", 1, 4)
        path = input("请输入导出文件路径（默认 analysis_export.csv）: ").strip() or "analysis_export.csv"
        try:
            if choice == 1:
                info = self.analytics.export_activity_ranking_csv(path)
            elif choice == 2:
                player = self._pick_existing_player()
                if player is None:
                    return
                info = self.analytics.export_win_rate_csv(path, player.player_id)
            elif choice == 3:
                info = self.analytics.export_heatmap_csv(path, self._pick_game_type())
            else:
                info = self.analytics.export_patterns_csv(path, self._pick_game_type())
        except (OSError, ValueError) as error:
            print(f"导出失败：{error}")
            return
        print(f"已导出到 {info['filePath']}（导出时间 {format_time(info['exportedAt'])}）")

    # ----- system settings -----
    def system_settings(self):
        while True:
            print("\n----- 玩家与系统设置 -----")
            print("1. 玩家档案管理（查看/新建/删除）")
            print("2. 棋盘显示样式切换")
            print("3. 清空全部系统数据（恢复默认状态）")
            print("0. 返回")
            choice = ask_number("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_board_style()
            else:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print(f"\n玩家档案（{len(players)} 个，显示上限 {self.config.max_player_profiles}）:")
            for player in players:
                print(f"  [{player.player_id}] {player.name}")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = ask_number("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                print("创建成功。" if player else "创建失败：名称为空、过长或已存在。")
            else:
                raw = input("请输入要删除的玩家ID: ").strip()
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家ID不存在。")

    def _switch_board_style(self):
        print("当前样式: " + STYLE_NAMES.get(self.config.board_display_style, "标准"))
        for index, style in enumerate(BOARD_DISPLAY_STYLES, start=1):
            print(f"{index}. {STYLE_NAMES[style]} ({style})")
        choice = ask_number("请选择棋盘样式: ", 1, len(BOARD_DISPLAY_STYLES))
        style = BOARD_DISPLAY_STYLES[choice - 1]
        if self.config.set_board_display_style(style):
            print(f"棋盘样式已切换为 {STYLE_NAMES[style]}。")
        else:
            print("保存配置失败，样式未改变。")

    def _clear_all_data(self):
        confirm = input("此操作将删除所有对局与玩家数据并恢复默认配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        self.last_exit_state = self.config.last_exit_state
        print("系统数据已清空，配置已恢复默认状态。")
