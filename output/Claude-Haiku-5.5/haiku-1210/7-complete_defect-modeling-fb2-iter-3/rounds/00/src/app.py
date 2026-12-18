"""Command-line application: main menu, battle lobby, history, analysis and configuration."""

import datetime
import json
import os

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle_records.db")
DEFAULT_EXPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")
GAME_TYPE_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
STYLE_CHOICES = {"1": "compact", "2": "standard", "3": "expanded"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


class _ExitRequested(Exception):
    """Raised when standard input is closed; the application shuts down cleanly."""


class BoardGameApp:
    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ----- top level -----------------------------------------------------
    def run(self):
        try:
            self._startup_notice()
            self._main_loop()
        except (_ExitRequested, KeyboardInterrupt):
            print()
        finally:
            self._save_exit_state()
            self.db.close()
        print("感谢使用，再见！")

    def _startup_notice(self):
        unfinished = self.db.list_unfinished_battles()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成对局（最近一场编号 {unfinished[0]['battle_id']}），"
                  "可通过“Continue Battle”恢复。")

    def _save_exit_state(self):
        try:
            unfinished = self.db.list_unfinished_battles()
        except RuntimeError:
            return
        self.config.set_last_exit_battle_id(unfinished[0]["battle_id"] if unfinished else None)

    def _print_main_menu(self):
        print("\n==============================================")
        print("  棋类对战与数据统计系统 (Board Game Battle System)")
        print("==============================================")
        print("1. Start New Battle      开始新对局")
        print("2. Continue Battle       继续对局")
        print("3. View Historical Data  查看历史数据")
        print("4. Data Analysis Center  数据分析中心")
        print("5. Exit System           退出系统")
        print("提示：输入 C 进入系统配置（玩家管理 / 显示风格 / 清空数据）")

    def _main_loop(self):
        while True:
            self._print_main_menu()
            choice = self._ask("请选择功能编号: ", {"1", "2", "3", "4", "5", "c"})
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "c":
                self.system_config()
            elif choice == "5":
                return

    # ----- input helpers -------------------------------------------------
    def _input(self, prompt):
        try:
            return input(prompt).strip()
        except EOFError:
            raise _ExitRequested()

    def _ask(self, prompt, options):
        while True:
            raw = self._input(prompt).lower()
            if raw in options:
                return raw
            print(f"输入无效，请输入可选项之一：{' / '.join(sorted(options))}")

    def _pick_number(self, prompt, maximum):
        while True:
            raw = self._input(prompt)
            if raw.isdigit() and 0 <= int(raw) <= maximum:
                return int(raw)
            print(f"输入无效，请输入 0-{maximum} 之间的数字。")

    @staticmethod
    def _format_time(timestamp):
        if timestamp is None:
            return "-"
        return datetime.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")

    def _player_from_db(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, player_id)

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n{title}")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name}")
            if not players:
                print("  （暂无玩家）")
            print("  n. 新建玩家    0. 返回")
            raw = self._input("请输入选项: ").lower()
            if raw == "0":
                return None
            if raw == "n":
                name = self._input("请输入新玩家名称: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能重复且不超过 20 个字符。")
                    continue
                print(f"已创建玩家 {player.name}")
                if player.player_id == exclude_id:
                    continue
                return player
            if raw.isdigit() and 1 <= int(raw) <= len(players):
                player = players[int(raw) - 1]
                if player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请重新选择。")

    # ----- 1. new battle ------------------------------------------------
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        print("1. 五子棋")
        print("2. 中国象棋")
        print("0. 返回")
        choice = self._pick_number("请选择棋类: ", 2)
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        first_label = "选择玩家一（五子棋黑方 / 象棋红方）"
        second_label = "选择玩家二（五子棋白方 / 象棋黑方）"
        player1 = self._select_player(first_label)
        if player1 is None:
            return
        player2 = self._select_player(second_label, exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start()
        game.run()

    # ----- 2. continue battle -------------------------------------------
    def continue_battle(self):
        battles = self.db.list_unfinished_battles()
        if not battles:
            print("没有未完成的对局。")
            return
        print("\n--- 未完成对局 ---")
        for index, battle in enumerate(battles, start=1):
            print(f"{index}. #{battle['battle_id']} {GAME_TYPE_NAMES.get(battle['game_type'], '')} "
                  f"{self._player_from_db(battle['player1_id']).name} vs "
                  f"{self._player_from_db(battle['player2_id']).name} "
                  f"开始于 {self._format_time(battle['start_time'])} "
                  f"已走 {battle['total_moves']} 手")
        print("0. 返回")
        choice = self._pick_number("请选择要恢复的对局: ", len(battles))
        if choice == 0:
            return
        battle = battles[choice - 1]
        snapshot = self.db.latest_snapshot(battle["battle_id"])
        moves = []
        if snapshot is not None:
            try:
                moves = json.loads(snapshot["state_data"]).get("moves", [])
            except (ValueError, AttributeError):
                print("快照数据损坏，无法恢复该对局。")
                return
        game_cls = GAME_CLASSES.get(battle["game_type"])
        if game_cls is None:
            print("未知的棋类类型，无法恢复。")
            return
        game = game_cls(self._player_from_db(battle["player1_id"]),
                        self._player_from_db(battle["player2_id"]), self.db, self.config)
        try:
            game.resume(battle["battle_id"], moves, battle["start_time"])
        except ValueError as error:
            print(f"恢复失败：{error}")
            return
        print(f"已恢复对局 #{battle['battle_id']}，共 {len(moves)} 手。")
        game.run()

    # ----- 3. history ----------------------------------------------------
    def view_history(self):
        battles = self.db.list_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        names = self.db.get_player_name_map()
        print(f"\n{'ID':>4}  {'类型':<8} {'玩家一':<12} {'玩家二':<12} "
              f"{'开始时间':<19} {'结束时间':<19} {'手数':>4}  {'结果':<14} 状态")
        for battle in battles:
            p1 = names.get(battle["player1_id"], battle["player1_id"])
            p2 = names.get(battle["player2_id"], battle["player2_id"])
            if battle["status"] != "finished":
                result = "进行中"
            elif battle["winner_id"] is None:
                result = "和棋"
            else:
                result = f"{names.get(battle['winner_id'], battle['winner_id'])} 胜"
            if battle["victory_result"] and battle["status"] == "finished":
                result += f"({battle['victory_result']})"
            print(f"{battle['battle_id']:>4}  {GAME_TYPE_NAMES.get(battle['game_type'], ''):<8} "
                  f"{p1:<12} {p2:<12} {self._format_time(battle['start_time']):<19} "
                  f"{self._format_time(battle['end_time']):<19} {battle['total_moves']:>4}  "
                  f"{result:<14} {battle['status']}")
            if battle["key_move_sequence"]:
                print(f"      走法: {battle['key_move_sequence']}")
        input_hint = self._input("按 Enter 返回主菜单...")
        del input_hint

    # ----- 4. analysis ---------------------------------------------------
    def analysis_center(self):
        while True:
            print("\n--- 数据分析中心 ---")
            print("1. 近 7 天对局频率排行")
            print("2. 胜率统计")
            print("3. 高频走法与开局热力图")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回")
            choice = self._ask("请选择: ", {"0", "1", "2", "3", "4"})
            if choice == "0":
                return
            if choice == "1":
                self._activity_report()
            elif choice == "2":
                self._win_rate_report()
            elif choice == "3":
                self._pattern_report()
            elif choice == "4":
                self._export_report()

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近 7 天没有对局记录。")
            return
        print("\n近 7 天对局频率排行：")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  {rank}. {name}: {count} 场")

    def _win_rate_report(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家。")
            return
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name}")
        choice = self._pick_number("选择玩家 (0 返回): ", len(players))
        if choice == 0:
            return
        player = players[choice - 1]
        print("类型筛选: 0. 全部  1. 五子棋  2. 中国象棋")
        type_choice = self._ask("请选择: ", {"0", "1", "2"})
        game_type = {"0": None, "1": "gomoku", "2": "xiangqi"}[type_choice]
        print(f"\n{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id, game_type):.2%}")
        weekly = self.analytics.get_win_rate_by_period(player.player_id, "weekly", game_type)
        monthly = self.analytics.get_win_rate_by_period(player.player_id, "monthly", game_type)
        print("按周胜率:")
        for label, rate in weekly.items():
            print(f"  {label}: {rate:.2%}")
        print("按月胜率:")
        for label, rate in monthly.items():
            print(f"  {label}: {rate:.2%}")
        print("按对手水平胜率:")
        levels = {"beginner": "新手", "intermediate": "进阶", "advanced": "高手"}
        for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type).items():
            print(f"  {levels[level]}: {rate:.2%}")

    def _pattern_report(self):
        print("棋类: 1. 五子棋  2. 中国象棋")
        choice = self._ask("请选择: ", {"1", "2"})
        game_type = "gomoku" if choice == "1" else "xiangqi"
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=2,
                                                         pattern_length=3, opening_moves=10)
        print(f"\n高频开局走法序列（前 10 手，支持度 >= 2，共 {len(patterns)} 条）：")
        if not patterns:
            print("  暂无满足条件的序列。")
        for sequence, support in patterns[:15]:
            print(f"  {sequence}  (support={support})")
        print()
        print(self.analytics.opening_heatmap(game_type, opening_moves=10))

    def _export_report(self):
        raw = self._input(f"导出路径（回车使用默认 {DEFAULT_EXPORT_PATH}）: ")
        path = raw or DEFAULT_EXPORT_PATH
        try:
            written = self.analytics.export_csv(path, days=7)
        except OSError as error:
            print(f"导出失败：{error}")
            return
        print(f"分析结果已导出至 {written}")

    # ----- 5. system configuration --------------------------------------
    def system_config(self):
        while True:
            style = self.config.get_display_style()
            print("\n--- 系统配置 ---")
            print("1. 玩家管理（新建 / 删除）")
            print(f"2. 棋盘显示风格（当前: {STYLE_NAMES.get(style, style)}）")
            print("3. 清空全部系统数据")
            print("0. 返回")
            choice = self._ask("请选择: ", {"0", "1", "2", "3"})
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._change_style()
            elif choice == "3":
                self._clear_all_data()

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n--- 玩家管理 ---")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            if not players:
                print("  （暂无玩家）")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask("请选择: ", {"0", "1", "2"})
            if choice == "0":
                return
            if choice == "1":
                name = self._input("请输入玩家名称: ")
                player = self.players.create_player(name)
                print(f"已创建玩家 {player.name}" if player else
                      "创建失败：名称不能为空、不能重复且不超过 20 个字符。")
            else:
                if not players:
                    print("没有可删除的玩家。")
                    continue
                index = self._pick_number("输入要删除的玩家序号 (0 取消): ", len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if self.players.delete_player(target.player_id):
                    print(f"已删除玩家 {target.name}（其历史对局记录保留）")
                else:
                    print("删除失败。")

    def _change_style(self):
        print("1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = self._pick_number("请选择显示风格: ", 3)
        if choice == 0:
            return
        if self.config.set_display_style(STYLE_CHOICES[str(choice)]):
            print(f"棋盘显示风格已切换为 {STYLE_NAMES[STYLE_CHOICES[str(choice)]]}。")

    def _clear_all_data(self):
        print("警告：此操作将清空全部玩家、对局、日志与配置数据。")
        answer = self._input("输入 YES 确认清空: ")
        if answer != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("系统数据已清空，已恢复默认状态。")


def main():
    app = BoardGameApp()
    app.run()
