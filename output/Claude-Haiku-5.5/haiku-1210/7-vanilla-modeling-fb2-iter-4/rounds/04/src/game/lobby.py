"""Game lobby: main menu, system configuration, history viewing and the analysis center."""

import os
from datetime import datetime

from game.base_battle import RESULT_TEXT
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, STORAGE_DIR

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_NAMES = {"novice": "新手", "intermediate": "中级", "expert": "高手"}


def format_timestamp(ts):
    if ts is None:
        return "-"
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError):
        return "-"


class GameLobby:
    """Top-level interactive controller."""

    MENU_OPTIONS = [
        "开始新对局",
        "继续对局",
        "查看历史数据",
        "数据分析中心",
        "退出系统",
    ]

    def __init__(self, db_manager, config_manager, player_manager, analytics_center):
        self.menu_options = list(self.MENU_OPTIONS)
        self.db = db_manager
        self.config = config_manager
        self.player_manager = player_manager
        self.analytics = analytics_center
        self.active_game = None
        self.running = False

    @property
    def last_exit_time(self):
        return self.config.last_exit_time

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def run(self):
        self.running = True
        try:
            self.show_welcome()
            while self.running:
                self.show_menu()
                choice = input("请输入功能编号: ").strip().lower()
                if choice in ("c", "config"):
                    self.system_config()
                    continue
                if not choice.isdigit() or not (1 <= int(choice) <= len(self.menu_options)):
                    print("输入错误：请输入 1 至 5 之间的数字编号（或输入 c 进入系统配置）。")
                    continue
                self.dispatch(int(choice))
        except (KeyboardInterrupt, EOFError):
            print("\n检测到中断，正在保存数据...")
        finally:
            self.shutdown()

    def dispatch(self, choice):
        if choice == 1:
            self.start_new_battle()
        elif choice == 2:
            self.continue_battle()
        elif choice == 3:
            self.view_history()
        elif choice == 4:
            self.analysis_center()
        elif choice == 5:
            self.exit_system()

    def exit_system(self):
        self.running = False
        print("感谢使用，再见！")

    def shutdown(self):
        if self.active_game is not None:
            self.active_game.suspend()
            self.active_game = None
        self.config.set_last_exit_time(datetime.now())
        self.db.close()

    def show_welcome(self):
        print("=" * 50)
        print("        欢迎使用棋类对战与数据统计系统")
        print("=" * 50)
        last = self.last_exit_time
        print(f"上次退出时间：{last.strftime('%Y-%m-%d %H:%M:%S') if last else '首次使用'}")
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局，可在“继续对局”中恢复。")

    def show_menu(self):
        print("\n----- 主菜单 -----")
        for idx, option in enumerate(self.menu_options, 1):
            print(f"{idx}. {option}")
        print("（输入 c 进入系统配置）")

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _ask_index(self, prompt, count):
        while True:
            raw = input(prompt).strip()
            if raw in ("", "0"):
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw)
            print(f"输入错误：请输入 1 到 {count} 之间的编号，或输入 0 返回。")

    def _choose_player(self, players, prompt, exclude=None):
        while True:
            idx = self._ask_index(prompt, len(players))
            if idx is None:
                return None
            player = players[idx - 1]
            if exclude is not None and player.player_id == exclude.player_id:
                print("该玩家已作为另一方选择，请选择其他玩家。")
                continue
            return player

    def _print_players(self, players):
        print(f"{'编号':<6}{'玩家名称':<22}{'玩家ID':<14}")
        for idx, player in enumerate(players, 1):
            print(f"{idx:<6}{player.name:<22}{player.player_id:<14}")

    def _player_names(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _create_game(self, game_type, player1, player2):
        cls = GAME_CLASSES[game_type]
        return cls(player1, player2, self.db, self.config)

    def _play_game(self, game):
        self.active_game = game
        game.play()
        self.active_game = None

    # ------------------------------------------------------------------
    # 1. new battle
    # ------------------------------------------------------------------
    def start_new_battle(self):
        print("请选择游戏类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._ask_index("请输入编号: ", 2)
        if choice is None:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        players = self.player_manager.list_players()
        if len(players) < 2:
            print("玩家数量不足，至少需要 2 名玩家。请先在系统配置中创建玩家。")
            return
        self._print_players(players)
        first = self._choose_player(players, "请选择先手玩家（输入编号，0 返回）: ")
        if first is None:
            return
        second = self._choose_player(players, "请选择对手玩家（输入编号，0 返回）: ", exclude=first)
        if second is None:
            return
        game = self._create_game(game_type, first, second)
        game.start()
        self._play_game(game)

    # ------------------------------------------------------------------
    # 2. continue battle
    # ------------------------------------------------------------------
    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("当前没有未完成的对局。")
            return
        names = self._player_names()
        print(f"{'编号':<6}{'类型':<10}{'玩家':<30}{'开始时间':<22}{'步数':<6}")
        for idx, row in enumerate(rows, 1):
            pair = f"{names.get(row['player1_id'], row['player1_id'])} vs " \
                   f"{names.get(row['player2_id'], row['player2_id'])}"
            print(f"{idx:<6}{GAME_NAMES.get(row['game_type'], row['game_type']):<10}"
                  f"{pair:<30}{format_timestamp(row['start_time']):<22}{row['total_moves']:<6}")
        idx = self._ask_index("请选择要继续的对局编号（0 返回）: ", len(rows))
        if idx is None:
            return
        row = rows[idx - 1]
        player1 = self.player_manager.get_player(row["player1_id"])
        player2 = self.player_manager.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家信息缺失，无法恢复该对局。")
            return
        game = self._create_game(row["game_type"], player1, player2)
        game.resume(row["game_id"])
        if game.ended:
            print("该对局已在恢复时判定结束。")
            print(game.result_text())
            return
        print(f"已恢复对局 #{row['game_id']}，共 {len(game.moves)} 步。")
        self._play_game(game)

    # ------------------------------------------------------------------
    # 3. history
    # ------------------------------------------------------------------
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._player_names()
        print(f"{'编号':<6}{'类型':<8}{'对局双方':<28}{'开始时间':<21}{'结束时间':<21}"
              f"{'步数':<6}{'胜者':<12}{'结果':<12}{'状态':<8}")
        for g in games:
            pair = f"{names.get(g['player1_id'], g['player1_id'])} vs " \
                   f"{names.get(g['player2_id'], g['player2_id'])}"
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            result = RESULT_TEXT.get(g["result_type"], g["result_type"] or "-")
            print(f"{g['game_id']:<6}{GAME_NAMES.get(g['game_type'], g['game_type']):<8}{pair:<28}"
                  f"{format_timestamp(g['start_time']):<21}{format_timestamp(g['end_time']):<21}"
                  f"{g['total_moves']:<6}{winner:<12}{result:<12}"
                  f"{STATUS_NAMES.get(g['status'], g['status']):<8}")
        raw = input("输入对局编号查看操作日志（直接回车返回）: ").strip()
        if raw.isdigit():
            logs = self.db.get_operation_logs(int(raw))
            if not logs:
                print("该对局没有操作日志。")
            for log in logs:
                print(f"[{format_timestamp(log['timestamp'])}] {log['operation_type']}: {log['details']}")

    # ------------------------------------------------------------------
    # 4. analysis center
    # ------------------------------------------------------------------
    def analysis_center(self):
        options = [
            "近7天对战频率排行",
            "胜率统计",
            "五子棋开局热力图与高频序列",
            "导出分析结果（CSV）",
        ]
        while True:
            print("\n----- 数据分析中心 -----")
            for idx, option in enumerate(options, 1):
                print(f"{idx}. {option}")
            print("0. 返回主菜单")
            choice = self._ask_index("请选择分析功能: ", len(options))
            if choice is None:
                return
            if choice == 1:
                self._show_activity()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_heatmap()
            elif choice == 4:
                self._export()

    def _show_activity(self):
        print("近7天对战频率排行（滑动窗口统计）")
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking or all(count == 0 for _, count in ranking):
            print("近7天内没有对战记录。")
            return
        print(f"{'排名':<6}{'玩家':<24}{'7天对战次数':<12}")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:<6}{name:<24}{count:<12}")

    def _ask_game_type_filter(self):
        print("请选择游戏类型筛选：1. 全部  2. 五子棋  3. 中国象棋  0. 返回")
        choice = self._ask_index("请输入编号: ", 3)
        if choice is None:
            return None, False
        if choice == 1:
            return None, True
        return ("gomoku" if choice == 2 else "xiangqi"), True

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家。")
            return
        self._print_players(players)
        player = self._choose_player(players, "请选择玩家（0 返回）: ")
        if player is None:
            return
        game_type, ok = self._ask_game_type_filter()
        if not ok:
            return
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        label = GAME_NAMES.get(game_type, "全部游戏类型")
        print(f"{player.name} 在【{label}】中的总胜率：{rate:.4f}（{rate:.2%}）")
        print("请选择统计周期：1. 每周  2. 每月")
        period_choice = self._ask_index("请输入编号: ", 2)
        if period_choice is None:
            return
        period = "weekly" if period_choice == 1 else "monthly"
        rows = self.analytics.get_win_rate_breakdown(player.player_id, period, game_type)
        if not rows:
            print("暂无可统计的对局。")
            return
        print(f"{'游戏类型':<10}{'周期':<12}{'对手水平':<12}{'对局数':<8}{'胜场':<8}{'胜率':<8}")
        for item in rows:
            print(f"{GAME_NAMES.get(item['gameType'], item['gameType']):<10}{item['period']:<12}"
                  f"{LEVEL_NAMES.get(item['opponentLevel'], item['opponentLevel']):<12}"
                  f"{item['games']:<8}{item['wins']:<8}{item['winRate']:.2%}")

    def _show_heatmap(self):
        result = self.analytics.build_opening_heatmap("gomoku", 10)
        print(result["asciiOutput"])
        patterns = result["patterns"]
        if not patterns:
            print("暂无足够的已结束五子棋对局用于挖掘高频序列。")
            return
        print("\n高频开局序列（前10步，PrefixSpan）：")
        for item in patterns:
            print(f"  {item['sequence']}   支持度：{item['support']}")

    def _export(self):
        print("请选择导出类型：1. 对战频率排行  2. 胜率统计  3. 开局高频序列  0. 返回")
        choice = self._ask_index("请输入编号: ", 3)
        if choice is None:
            return
        kind = {1: "activity", 2: "win_rate", 3: "openings"}[choice]
        default_path = self.analytics.default_export_path(kind)
        path = input(f"请输入导出路径（回车使用默认路径 {default_path}）: ").strip() or default_path
        try:
            report = self.analytics.export_report(kind, path)
        except (OSError, ValueError) as exc:
            print(f"导出失败：{exc}")
            return
        print(f"导出成功：{report['filePath']}")
        print(f"字段说明：{report['headerDescription']}")

    # ------------------------------------------------------------------
    # system configuration (reachable via 'c' at the main menu)
    # ------------------------------------------------------------------
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print("1. 玩家管理")
            print("2. 棋盘显示样式（当前：{}）".format(
                STYLE_NAMES.get(self.config.board_display_style, self.config.board_display_style)))
            print("3. 清空所有数据")
            print("0. 返回主菜单")
            choice = self._ask_index("请选择配置项: ", 3)
            if choice is None:
                return
            if choice == 1:
                self.manage_players()
            elif choice == 2:
                self.switch_board_style()
            elif choice == 3:
                self.clear_all_data()

    def manage_players(self):
        while True:
            print("\n----- 玩家管理（最多 {} 名）-----".format(self.player_manager.max_profiles))
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 列出玩家")
            print("0. 返回")
            choice = self._ask_index("请选择操作: ", 3)
            if choice is None:
                return
            if choice == 1:
                name = input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print(f"创建失败：{self.player_manager.last_error}")
                else:
                    print(f"创建成功：{player.name}（ID: {player.player_id}）")
            elif choice == 2:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                    continue
                self._print_players(players)
                target = self._choose_player(players, "请选择要删除的玩家编号（0 返回）: ")
                if target is None:
                    continue
                confirm = input(f"确认删除玩家 {target.name}？(y/N): ").strip().lower()
                if confirm == "y":
                    if self.player_manager.delete_player(target.player_id):
                        print("删除成功。")
                    else:
                        print("删除失败。")
            elif choice == 3:
                players = self.player_manager.list_players()
                if not players:
                    print("暂无玩家。")
                else:
                    self._print_players(players)

    def switch_board_style(self):
        print("请选择棋盘显示样式：1. 紧凑  2. 标准  3. 扩展  0. 返回")
        choice = self._ask_index("请输入编号: ", 3)
        if choice is None:
            return
        style = list(BOARD_STYLES)[choice - 1]
        self.config.set_board_display_style(style)
        print(f"棋盘显示样式已切换为：{STYLE_NAMES[style]}")

    def clear_all_data(self):
        print("警告：此操作将删除所有对局、玩家与操作日志，并恢复默认配置。")
        confirm = input("请输入 CONFIRM 以确认清空: ").strip()
        if confirm != "CONFIRM":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复为默认状态。")
