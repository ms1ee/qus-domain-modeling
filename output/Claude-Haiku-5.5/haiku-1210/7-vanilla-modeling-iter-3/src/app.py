"""Main lobby, system configuration and data analysis menus."""

import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(PROJECT_ROOT, "data", "battles.db")
DEFAULT_EXPORT_PATH = os.path.join(PROJECT_ROOT, "data", "analysis_export.csv")

GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜", "draw": "平局", "forfeit": "认输", "stalemate": "困毙"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
LEVEL_NAMES = {
    "novice": "新手(<5局)",
    "intermediate": "中级(5-19局)",
    "expert": "高手(>=20局)",
}


def fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def safe_int(raw):
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


class Application:
    """Top-level controller implementing the main menu and sub-modules."""

    def __init__(self, db_path=DEFAULT_DB_PATH, config_path=None):
        self.config = ConfigManager(config_path)
        self.config.load()
        self.db = DatabaseManager(db_path)
        self.players = PlayerManager(self.db, self.config.max_players)
        self.analytics = AnalyticsCenter(self.db)
        self._running = True
        self._closed = False

    # ------------------------------------------------------------------ main
    def run(self):
        try:
            self._check_recovery()
            while self._running:
                self._print_menu()
                choice = input("请输入功能编号 (1-5，输入 C 进入系统配置): ").strip()
                if choice == "1":
                    self.start_new_battle()
                elif choice == "2":
                    self.continue_battle()
                elif choice == "3":
                    self.view_history()
                elif choice == "4":
                    self.analysis_center()
                elif choice == "5":
                    self.exit_system()
                elif choice.lower() == "c":
                    self.system_config()
                else:
                    print("输入错误：请输入 1-5 之间的数字（或输入 C 进入系统配置）。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入结束，正在退出系统...")
        finally:
            self.shutdown()

    def _print_menu(self):
        print("\n==================== 棋类对战与数据统计系统 ====================")
        print(" 1. Start New Battle      开始新对局")
        print(" 2. Continue Battle       继续对局")
        print(" 3. View Historical Data  查看历史数据")
        print(" 4. Data Analysis Center  数据分析中心")
        print(" 5. Exit System           退出系统")
        print(" (C. 系统配置)")
        print("================================================================")

    def _check_recovery(self):
        unfinished = self.db.get_unfinished_battles()
        ids = [b["battle_id"] for b in unfinished]
        self.config.set_unfinished_battle_ids(ids)
        if ids:
            print(f"检测到 {len(ids)} 局未完成的对局（上次退出或异常中断时保存），"
                  "可通过 [2] 继续对局进行恢复。")

    def exit_system(self):
        self._running = False
        print("感谢使用，再见！")

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        try:
            unfinished = self.db.get_unfinished_battles()
            self.config.set_unfinished_battle_ids([b["battle_id"] for b in unfinished])
            self.config.save()
        finally:
            self.db.close()

    # ------------------------------------------------------------ shared
    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _select_player(self, title, exclude=None):
        players = self.players.list_players()
        if not players:
            print("暂无玩家，请先在系统配置中创建玩家。")
            return None
        for i, p in enumerate(players, 1):
            print(f" {i}. {p.name} ({p.player_id})")
        raw = input(f"{title} (输入序号，0 取消): ").strip()
        idx = safe_int(raw)
        if idx is None:
            print("输入错误：请输入数字序号。")
            return None
        if idx == 0:
            return None
        if not 1 <= idx <= len(players):
            print("输入错误：序号超出范围。")
            return None
        player = players[idx - 1]
        if exclude is not None and player.player_id == exclude.player_id:
            print("输入错误：不能选择同一名玩家。")
            return None
        return player

    def _choose_game_type(self, allow_all=False):
        print(" 1. 五子棋 (gomoku)")
        print(" 2. 中国象棋 (xiangqi)")
        if allow_all:
            print(" 0. 全部棋种")
        raw = input("请选择棋种: ").strip()
        if raw == "1":
            return "gomoku"
        if raw == "2":
            return "xiangqi"
        if allow_all and raw == "0":
            return "all"
        print("输入错误：无效的棋种选项。")
        return None

    # ------------------------------------------------------- new / resume
    def start_new_battle(self):
        print("\n--- 开始新对局 ---")
        game_type = self._choose_game_type()
        if game_type is None:
            return
        if len(self.players.list_players()) < 2:
            print("玩家数量不足 2 人，请先在系统配置中创建玩家。")
            return
        p1 = self._select_player("请选择玩家1（先手，五子棋为黑子）")
        if p1 is None:
            return
        p2 = self._select_player("请选择玩家2", exclude=p1)
        if p2 is None:
            return
        game = GAME_CLASSES[game_type](p1, p2, self.db, self.config)
        game.run()

    def continue_battle(self):
        print("\n--- 继续对局 ---")
        unfinished = self.db.get_unfinished_battles()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        for i, b in enumerate(unfinished, 1):
            print(f" {i}. [ID {b['battle_id']}] {GAME_NAMES.get(b['game_type'], b['game_type'])} "
                  f"{names.get(b['player1_id'], b['player1_id'])} vs "
                  f"{names.get(b['player2_id'], b['player2_id'])} "
                  f"已走 {b['total_moves']} 手 (开始于 {fmt_time(b['start_time'])})")
        raw = input("请选择要恢复的对局序号 (0 取消): ").strip()
        idx = safe_int(raw)
        if idx is None or not 0 <= idx <= len(unfinished):
            print("输入错误：无效的序号。")
            return
        if idx == 0:
            return
        record = unfinished[idx - 1]
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("恢复失败：对局中的玩家已被删除。")
            return
        game = GAME_CLASSES[record["game_type"]](p1, p2, self.db, self.config)
        try:
            game.restore(record["battle_id"], record["move_sequence"], record["start_time"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print(f"已恢复对局 ID {record['battle_id']}，共 {game.total_moves()} 手。")
        game.run()

    # --------------------------------------------------------- history
    def view_history(self):
        battles = self.db.get_battles()
        if not battles:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print(f"{'ID':>4} {'棋种':<6} {'玩家1':<10} {'玩家2':<10} {'开始时间':<19} "
              f"{'结束时间':<19} {'步数':>4} {'结果':<14} 状态")
        for b in battles:
            result = "-"
            if b["status"] == "finished":
                if b["winner_id"]:
                    result = f"{names.get(b['winner_id'], b['winner_id'])}"
                    result += RESULT_NAMES.get(b["result"], "")
                else:
                    result = RESULT_NAMES.get(b["result"], "平局")
            print(f"{b['battle_id']:>4} {GAME_NAMES.get(b['game_type'], b['game_type']):<6} "
                  f"{names.get(b['player1_id'], b['player1_id']):<10} "
                  f"{names.get(b['player2_id'], b['player2_id']):<10} "
                  f"{fmt_time(b['start_time']):<19} {fmt_time(b['end_time']):<19} "
                  f"{b['total_moves']:>4} {result:<14} "
                  f"{'已结束' if b['status'] == 'finished' else '未完成'}")
        raw = input("输入对局 ID 查看详情（回车返回）: ").strip()
        if not raw:
            return
        battle_id = safe_int(raw)
        battle = self.db.get_battle(battle_id) if battle_id is not None else None
        if battle is None:
            print("未找到该对局。")
            return
        print(f"\n对局 ID: {battle['battle_id']}  棋种: {GAME_NAMES.get(battle['game_type'])}")
        print(f"关键走法: {battle['key_move_sequence'] or '-'}")
        print(f"完整走法: {battle['move_sequence'] or '-'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(battle_id):
            print(f"  [{fmt_time(log['timestamp'])}] {log['operation_type']}: {log['description']}")

    # ------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print(" 1. 7 日对局活跃度排名 (滑动窗口)")
            print(" 2. 胜率统计 (棋种 / 周期 / 对手等级)")
            print(" 3. 开局热力图 (ASCII)")
            print(" 4. 高频走法序列挖掘 (PrefixSpan)")
            print(" 5. 导出分析结果 (CSV)")
            print(" 0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._activity_report()
            elif choice == "2":
                self._win_rate_report()
            elif choice == "3":
                self._heatmap_report()
            elif choice == "4":
                self._pattern_report()
            elif choice == "5":
                self._export_report()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入 0-5 之间的数字。")

    def _activity_report(self):
        ranking = self.analytics.get_activity_ranking(7)
        print("\n排名  玩家            7日对局场次")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"{rank:>4}  {name:<14}  {count}")
        if not ranking:
            print("暂无玩家数据。")

    def _win_rate_report(self):
        player = self._select_player("请选择要统计的玩家")
        if player is None:
            return
        game_type = self._choose_game_type(allow_all=True)
        if game_type is None:
            return
        game_type = None if game_type == "all" else game_type
        overall = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"\n{player.name} 总胜率: {overall:.2%}")
        for period in ("weekly", "monthly"):
            print(f"-- 按{'周' if period == 'weekly' else '月'}统计 --")
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not stats:
                print("  暂无数据")
            for key, rate in stats.items():
                print(f"  {key}: {rate:.2%}")
        print("-- 按对手等级统计 --")
        levels = self.analytics.get_win_rate_by_opponent_level(player.player_id, game_type)
        if not levels:
            print("  暂无数据")
        for level, rate in levels.items():
            print(f"  {LEVEL_NAMES.get(level, level)}: {rate:.2%}")

    def _heatmap_report(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        print(self.analytics.generate_opening_heatmap(game_type))

    def _pattern_report(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=2,
                                                         max_length=3, top_n=15)
        if not patterns:
            print("没有满足最小支持度的高频走法序列。")
            return
        print("\n高频开局走法序列:")
        for i, (seq, support) in enumerate(patterns, 1):
            print(f"{i:>3}. {seq}  (支持度={support})")

    def _export_report(self):
        raw = input(f"导出路径 (回车使用默认 {DEFAULT_EXPORT_PATH}): ").strip()
        path = raw or DEFAULT_EXPORT_PATH
        try:
            saved = self.analytics.export_csv(path, days=7)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出至: {saved}")

    # ----------------------------------------------------- system config
    def system_config(self):
        while True:
            print("\n----- 系统配置 -----")
            print(f" 1. 玩家管理 (创建/删除，最多 {self.config.max_players} 名)")
            print(f" 2. 棋盘显示风格切换 (当前: {STYLE_NAMES.get(self.config.get_board_style())})")
            print(" 3. 清空所有系统数据")
            print(" 0. 返回主菜单")
            choice = input("请选择: ").strip()
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_board_style()
            elif choice == "3":
                self._clear_all_data()
            elif choice == "0":
                return
            else:
                print("输入错误：请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print("\n当前玩家:")
            if not players:
                print("  (暂无玩家)")
            for p in players:
                print(f"  {p.player_id}  {p.name}")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请选择: ").strip()
            if choice == "1":
                name = input("请输入玩家名称 (1-20 个字符，不可重复): ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空/重复/过长，或玩家数已达上限。")
                else:
                    print(f"创建成功：{player.name} ({player.player_id})")
            elif choice == "2":
                player = self._select_player("请选择要删除的玩家")
                if player is None:
                    continue
                confirm = input(f"确认删除玩家 {player.name}? (y/n): ").strip().lower()
                if confirm == "y" and self.players.delete_player(player.player_id):
                    print("玩家已删除（历史对局记录保留）。")
                elif confirm != "y":
                    print("已取消。")
                else:
                    print("删除失败。")
            elif choice == "0":
                return
            else:
                print("输入错误：请输入 0-2 之间的数字。")

    def _switch_board_style(self):
        print(" 1. 紧凑 (compact)\n 2. 标准 (standard)\n 3. 扩展 (expanded)")
        choice = input("请选择棋盘风格: ").strip()
        mapping = {"1": "compact", "2": "standard", "3": "expanded"}
        if choice not in mapping:
            print("输入错误：无效的风格选项。")
            return
        style = mapping[choice]
        if style in BOARD_STYLES and self.config.set_board_style(style):
            self.config.save()
            print(f"棋盘风格已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = input("警告：将清空所有玩家、对局与日志数据并恢复默认设置。输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        self.config.save()
        print("系统数据已清空，已恢复默认状态。")
