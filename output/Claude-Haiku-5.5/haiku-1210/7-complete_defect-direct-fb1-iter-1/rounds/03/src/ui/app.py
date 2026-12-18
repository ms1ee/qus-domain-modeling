"""Lobby menu, submenus and application wiring for the command line system."""

import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import (
    BOARD_STYLES,
    ConfigManager,
    DEFAULT_DB_PATH,
    DEFAULT_EXPORT_PATH,
)

GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "finished": "已结束"}
REASON_NAMES = {
    "five_in_a_row": "五连",
    "forfeit": "认输",
    "draw": "平局",
    "checkmate": "将死",
    "stalemate": "无子可动",
}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def format_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class App:
    """Top-level application controller."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- startup / main loop -----
    def run(self):
        print("=" * 56)
        print("   棋类对战与数据统计系统 (Board Game Battle & Statistics)")
        print("=" * 56)
        self._show_unfinished_notice()
        try:
            while True:
                self._print_main_menu()
                choice = self._read_choice(["1", "2", "3", "4", "5", "c", "C"])
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    print("感谢使用，再见！")
                    break
                elif choice.lower() == "c":
                    self.system_config()
        except (EOFError, KeyboardInterrupt):
            print("\n检测到程序中断，当前状态已保存。")
        finally:
            self.config.save()
            self.db.close()

    def _show_unfinished_notice(self):
        info = self.config.get_unfinished_game()
        if not info:
            return
        record = self.db.get_game(info.get("game_id"))
        if record and record["status"] == "ongoing":
            print(f"检测到上次未完成的{GAME_TYPE_NAMES.get(record['game_type'], '')}对局 "
                  f"(ID {record['game_id']})，可通过「继续对局」恢复。")

    def _print_main_menu(self):
        print("\n============== 主菜单 ==============")
        print("1. 开始新对局 (Start New Battle)")
        print("2. 继续对局 (Continue Battle)")
        print("3. 查看历史数据 (View Historical Data)")
        print("4. 数据分析中心 (Data Analysis Center)")
        print("5. 退出系统 (Exit System)")
        print("c. 系统配置 (System Configuration)")

    def _read_choice(self, valid):
        while True:
            raw = input("请输入功能编号: ").strip()
            if raw in valid:
                return raw
            print("输入无效：请输入菜单中的数字编号(1-5)，或输入 c 进入系统配置。")

    def _read_int(self, prompt, minimum, maximum):
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and minimum <= int(raw) <= maximum:
                return int(raw)
            print(f"输入无效：请输入 {minimum} 至 {maximum} 之间的数字。")

    # ----- players -----
    def _print_players(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家，请先新建玩家。")
            return
        print(f"{'ID':<6}{'名称'}")
        for player in players:
            print(f"{player.player_id:<6}{player.name}")

    def _choose_player(self, label, exclude_id=None):
        while True:
            self._print_players()
            raw = input(f"请选择{label}的玩家ID，输入 n 新建玩家，0 返回: ").strip()
            if raw == "0":
                return None
            if raw.lower() == "n":
                name = input("请输入新玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过20个字符或已存在。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})。")
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同。")
                    continue
                return player
            if raw.isdigit():
                player = self.player_manager.get_player(int(raw))
                if player is None:
                    print("玩家不存在，请重新输入。")
                elif exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                else:
                    return player
                continue
            print("输入无效，请输入玩家ID、n 或 0。")

    # ----- game creation / restore -----
    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        return XiangqiGame(player1, player2, self.db, self.config)

    def _restore_game(self, record):
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return None
        game = self._create_game(record["game_type"], player1, player2)
        tokens = record["move_sequence"].split()
        try:
            game.load_state(record["game_id"], record["start_time"], tokens)
        except ValueError as exc:
            print(f"对局数据损坏，无法恢复: {exc}")
            return None
        print(f"已恢复对局 ID {record['game_id']}，共 {len(tokens)} 步。")
        return game

    # ----- menu actions -----
    def start_new_battle(self):
        print("请选择对局类型: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = self._read_int("请输入编号: ", 0, 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        player1 = self._choose_player("玩家1(先手)")
        if player1 is None:
            return
        player2 = self._choose_player("玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = self._create_game(game_type, player1, player2)
        game.play()

    def continue_battle(self):
        ongoing = self.db.list_games(status="ongoing")
        if not ongoing:
            print("当前没有未完成的对局。")
            return
        print(f"{'ID':<6}{'类型':<10}{'玩家1':<14}{'玩家2':<14}{'步数':<6}{'开始时间'}")
        names = self._name_map()
        for record in ongoing:
            print(f"{record['game_id']:<6}{GAME_TYPE_NAMES.get(record['game_type'], ''):<10}"
                  f"{names.get(record['player1_id'], '-'):<14}"
                  f"{names.get(record['player2_id'], '-'):<14}"
                  f"{record['total_moves']:<6}{format_time(record['start_time'])}")
        info = self.config.get_unfinished_game()
        if info:
            print(f"(上次退出时记录的对局 ID: {info.get('game_id')}，直接回车可继续该对局)")
        raw = input("请输入要继续的对局ID (0 返回): ").strip()
        if raw == "0":
            return
        if raw == "" and info:
            game_id = info.get("game_id")
        elif raw.isdigit():
            game_id = int(raw)
        else:
            print("输入无效。")
            return
        record = next((r for r in ongoing if r["game_id"] == game_id), None)
        if record is None:
            print("该对局不存在或已经结束。")
            return
        game = self._restore_game(record)
        if game is not None:
            game.play()

    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_player_rows()}

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        header = (f"{'ID':<5}{'类型':<9}{'玩家1':<12}{'玩家2':<12}{'开始时间':<21}"
                  f"{'结束时间':<21}{'步数':<6}{'胜者':<12}{'状态':<8}{'原因'}")
        print(header)
        print("-" * len(header))
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            print(f"{g['game_id']:<5}{GAME_TYPE_NAMES.get(g['game_type'], ''):<9}"
                  f"{names.get(g['player1_id'], '-'):<12}{names.get(g['player2_id'], '-'):<12}"
                  f"{format_time(g['start_time']):<21}{format_time(g['end_time']):<21}"
                  f"{g['total_moves']:<6}{winner:<12}"
                  f"{STATUS_NAMES.get(g['status'], g['status']):<8}"
                  f"{REASON_NAMES.get(g['result_reason'], g['result_reason'] or '-')}")
        raw = input("输入对局ID查看操作日志 (回车返回): ").strip()
        if raw.isdigit():
            logs = self.db.get_game_logs(int(raw))
            if not logs:
                print("该对局没有操作日志。")
            for entry in logs:
                print(f"{format_time(entry['timestamp'])} {entry['action']} {entry['detail']}")

    # ----- data analysis center -----
    def analysis_center(self):
        while True:
            print("\n----------- 数据分析中心 -----------")
            print("1. 7日对局频次排行 (Activity Ranking)")
            print("2. 胜率统计 (Win Rate)")
            print("3. 开局模式与热力图 (Opening Heatmap)")
            print("4. 导出分析结果 CSV (Export)")
            print("0. 返回主菜单")
            choice = self._read_int("请选择: ", 0, 4)
            if choice == 0:
                return
            if choice == 1:
                self._show_activity_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_openings()
            elif choice == 4:
                self._export_csv()

    def _show_activity_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print(f"{'排名':<6}{'玩家':<20}{'7日对局数'}")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:<6}{name:<20}{count}")

    def _show_win_rate(self):
        print("统计范围: 1. 全部  2. 五子棋  3. 中国象棋")
        choice = self._read_int("请选择: ", 1, 3)
        game_type = {1: None, 2: "gomoku", 3: "xiangqi"}[choice]
        self._print_players()
        raw = input("请输入要统计的玩家ID (0 返回): ").strip()
        if not raw.isdigit() or int(raw) == 0:
            return
        player = self.player_manager.get_player(int(raw))
        if player is None:
            print("玩家不存在。")
            return
        print(f"玩家 {player.name} 的总胜率: "
              f"{self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        print("按周胜率:")
        for key, rate in weekly.items():
            print(f"  {key}: {rate:.2%}")
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按月胜率:")
        for key, rate in monthly.items():
            print(f"  {key}: {rate:.2%}")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        level_names = {"novice": "新手对手", "intermediate": "中级对手", "expert": "高手对手"}
        print("按对手水平胜率:")
        for level, rate in levels.items():
            print(f"  {level_names.get(level, level)}: {rate:.2%}")

    def _show_openings(self):
        patterns = self.analytics.get_opening_patterns("gomoku", opening_length=6, min_support=2)
        print("高频开局走法序列 (前6步内, 支持度>=2):")
        if not patterns:
            print("  暂无足够的已结束五子棋对局。")
        for pattern, support in patterns[:10]:
            print(f"  {' -> '.join(pattern)}  (支持度 {support})")
        grid = self.analytics.get_opening_heatmap(opening_moves=10)
        print("\n开局热力图 (前10步落子分布):")
        print(AnalyticsCenter.render_heatmap(grid))

    def _export_csv(self):
        raw = input(f"导出路径 (回车默认 {DEFAULT_EXPORT_PATH}): ").strip()
        path = raw or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_csv(path)
            print(f"分析结果已导出到: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n----------- 系统配置 -----------")
            print("1. 玩家管理 (Player Management)")
            print("2. 棋盘显示样式 (Board Style)")
            print("3. 清空所有数据 (Clear All Data)")
            print("0. 返回主菜单")
            choice = self._read_int("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._manage_players()
            elif choice == 2:
                self._switch_board_style()
            elif choice == 3:
                self._clear_all_data()

    def _manage_players(self):
        while True:
            self._print_players()
            print("c. 新建玩家  d. 删除玩家  0. 返回")
            raw = input("请选择操作: ").strip().lower()
            if raw in ("", "0"):
                return
            if raw == "c":
                name = input("请输入玩家名称: ")
                player = self.player_manager.create_player(name)
                if player is None:
                    print("创建失败：名称为空、超过20个字符或已存在。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})。")
            elif raw == "d":
                raw_id = input("请输入要删除的玩家ID: ").strip()
                if raw_id.isdigit() and self.player_manager.delete_player(int(raw_id)):
                    print("玩家已删除。")
                else:
                    print("删除失败：玩家不存在。")
            else:
                print("输入无效，请输入 c、d 或 0。")

    def _switch_board_style(self):
        current = self.config.get_board_style()
        print(f"当前棋盘样式: {STYLE_NAMES.get(current, current)}")
        for index, style in enumerate(BOARD_STYLES, start=1):
            print(f"{index}. {STYLE_NAMES[style]} ({style})")
        choice = self._read_int("请选择样式编号 (0 返回): ", 0, len(BOARD_STYLES))
        if choice == 0:
            return
        self.config.set_board_style(BOARD_STYLES[choice - 1])
        print(f"棋盘样式已切换为: {STYLE_NAMES[BOARD_STYLES[choice - 1]]}")

    def _clear_all_data(self):
        confirm = input("此操作将清空所有玩家、对局与日志数据并恢复默认设置，输入 YES 确认: ")
        if confirm.strip() != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all_data()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
