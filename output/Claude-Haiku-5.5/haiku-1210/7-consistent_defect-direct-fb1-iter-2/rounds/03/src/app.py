"""Command line application: main menu, lobby, system configuration and data views."""
import os
import time

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, BOARD_STYLES

DEFAULT_DB_PATH = "board_game_data.db"
DEFAULT_EXPORT_PATH = "analysis_export.csv"
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}


def _fmt_time(ts):
    if not ts:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


class GameApp:
    def __init__(self, db_path=DEFAULT_DB_PATH, config=None):
        self.config = config or ConfigManager()
        self.db = DatabaseManager(db_path)
        self.player_manager = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.running = True

    # ------------------------------------------------------------------ main
    def run(self):
        try:
            print("=============================================")
            print("   棋类对战与数据统计系统")
            print("=============================================")
            self._check_unfinished()
            while self.running:
                self._show_main_menu()
                choice = input("请输入功能编号: ").strip().lower()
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
                elif choice == "s":
                    self.system_config()
                else:
                    print("输入无效，请输入菜单中的数字编号（1-5），或输入 s 进入系统配置。")
        except (EOFError, KeyboardInterrupt):
            print("\n检测到输入中断，正在保存状态并退出。")
            self.running = False
        finally:
            self._shutdown()

    def _show_main_menu(self):
        print("\n================ 主菜单 ================")
        print("1. 开始新对局")
        print("2. 继续对局")
        print("3. 查看历史数据")
        print("4. 数据分析中心")
        print("5. 退出系统")
        print("s. 系统配置（玩家管理 / 显示风格 / 清空数据）")
        print("========================================")

    def _check_unfinished(self):
        record = self.config.get_unfinished_battle()
        if record:
            print(f"检测到上次未完成的对局（编号 {record.get('game_id')}，"
                  f"类型 {GAME_NAMES.get(record.get('game_type'), '未知')}）。")
            print("可通过主菜单 2 继续该对局。")

    def _shutdown(self):
        self.config.save()
        self.db.close()

    def exit_system(self):
        self.running = False
        self.config.save()
        print("已保存系统状态，感谢使用，再见！")

    # --------------------------------------------------------- helpers
    def _names(self):
        return {p["player_id"]: p["name"] for p in self.db.get_players()}

    def _choose_index(self, prompt, count):
        while True:
            raw = input(prompt).strip()
            if raw == "0":
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            print("输入无效，请输入列表中的有效编号（0 返回）。")

    def _create_game(self, game_type, player1, player2):
        if game_type == "gomoku":
            return GomokuGame(player1, player2, self.db, self.config)
        if game_type == "xiangqi":
            return XiangqiGame(player1, player2, self.db, self.config)
        raise ValueError(f"未知的游戏类型: {game_type}")

    def _select_player(self, title, exclude_id=None):
        while True:
            players = self.player_manager.list_players()
            print(f"\n{title}")
            for i, p in enumerate(players, 1):
                print(f"  {i}. {p.name} (ID {p.player_id})")
            print("  n. 新建玩家    0. 返回")
            choice = input("请选择: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，且长度不超过 20 个字符）。")
                    continue
                print(f"已创建玩家 {player.name} (ID {player.player_id})。")
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请重新选择。")

    # ------------------------------------------------------------- lobby
    def start_new_battle(self):
        print("\n请选择游戏类型:")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  0. 返回")
        while True:
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice in ("1", "2"):
                game_type = "gomoku" if choice == "1" else "xiangqi"
                break
            print("输入无效，请输入 0、1 或 2。")

        player1 = self._select_player("请选择玩家一（黑方/红方）")
        if player1 is None:
            return
        player2 = self._select_player("请选择玩家二（白方/黑方）", exclude_id=player1.player_id)
        if player2 is None:
            return

        old = self.config.get_unfinished_battle()
        if old and old.get("game_id") is not None:
            self.db.mark_game_status(old["game_id"], "interrupted")
            self.config.set_unfinished_battle(None)
            self.config.save()

        game = self._create_game(game_type, player1, player2)
        game.start()
        self._after_game(game)

    def _after_game(self, game):
        if game.finished:
            print(f"\n对局已结束，结果记录已保存（对局编号 {game.game_id}）。")
        else:
            print(f"\n对局已保存（对局编号 {game.game_id}），可通过主菜单 2 继续。")

    def continue_battle(self):
        games = self.db.get_unfinished_games()
        if not games:
            print("当前没有未完成的对局。")
            return
        names = self._names()
        print("\n未完成的对局:")
        for i, g in enumerate(games, 1):
            print(f"  {i}. [编号 {g['game_id']}] {GAME_NAMES.get(g['game_type'], g['game_type'])} "
                  f"{names.get(g['player1_id'], '?')} vs {names.get(g['player2_id'], '?')} "
                  f"开始于 {_fmt_time(g['start_time'])}，已走 {g['total_moves']} 步")
        idx = self._choose_index("请选择要继续的对局编号（0 返回）: ", len(games))
        if idx is None:
            return
        record = games[idx]
        player1 = self.player_manager.get_player(record["player1_id"])
        player2 = self.player_manager.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("对局中的玩家信息缺失，无法继续。")
            return
        game = self._create_game(record["game_type"], player1, player2)
        game.resume(record["game_id"])
        print("对局已恢复，已从数据库载入历史步骤。")
        game.play()
        self._after_game(game)

    # ----------------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._names()
        header = (f"{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<19} "
                  f"{'结束时间':<19} {'步数':>5} {'胜者':<10} {'状态':<11}")
        print("\n" + header)
        print("-" * len(header))
        for g in games:
            winner = names.get(g["winner_id"], "-") if g["winner_id"] else "-"
            print(f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                  f"{names.get(g['player1_id'], '?'):<10} {names.get(g['player2_id'], '?'):<10} "
                  f"{_fmt_time(g['start_time']):<19} {_fmt_time(g['end_time']):<19} "
                  f"{g['total_moves']:>5} {winner:<10} {g['status']:<11}")
        raw = input("\n输入对局编号查看详细记录（回车返回）: ").strip()
        if not raw:
            return
        if not raw.isdigit():
            print("输入无效。")
            return
        detail = self.db.get_game(int(raw))
        if detail is None:
            print("未找到该对局。")
            return
        print(f"\n对局 {detail['game_id']} 详情：")
        print(f"  结果原因: {detail['result_reason'] or '-'}")
        print(f"  关键步序列: {detail['move_sequence'] or '-'}")
        moves = self.db.get_moves(detail["game_id"])
        if moves:
            print("  逐步记录:")
            for move_no, pid, pos in moves:
                print(f"    第{move_no:>3}步  {names.get(pid, '?'):<10} {pos}")
        logs = self.db.get_operation_logs(detail["game_id"])
        if logs:
            print("  操作日志:")
            for log in logs:
                print(f"    {_fmt_time(log['timestamp'])}  {log['action']}")

    # --------------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print("\n============ 数据分析中心 ============")
            print("1. 近7天活跃度排行（滑动窗口）")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果为 CSV")
            print("0. 返回主菜单")
            choice = input("请输入功能编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_activity()
            elif choice == "2":
                self._show_win_rate()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_csv()
            else:
                print("输入无效，请输入 0-4 之间的数字。")

    def _show_activity(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7天没有对战记录。")
            return
        print("\n近7天对战频率排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name:<12} 对战 {count} 场")

    def _show_win_rate(self):
        players = self.player_manager.list_players()
        if not players:
            print("暂无玩家数据。")
            return
        print("\n玩家列表:")
        for i, p in enumerate(players, 1):
            print(f"  {i}. {p.name} (ID {p.player_id})")
        idx = self._choose_index("请选择玩家编号（0 返回）: ", len(players))
        if idx is None:
            return
        pid = players[idx].player_id
        print(f"\n{players[idx].name} 的胜率统计:")
        for label, gtype in (("全部", None), ("五子棋", "gomoku"), ("中国象棋", "xiangqi")):
            rate = self.analytics.get_win_rate(pid, gtype)
            print(f"  {label}总胜率: {rate * 100:.2f}%")
        for period, label in (("weekly", "按周"), ("monthly", "按月")):
            rates = self.analytics.get_win_rate_by_period(pid, period)
            if rates:
                print(f"  {label}胜率:")
                for key, rate in rates.items():
                    print(f"    {key}: {rate * 100:.2f}%")
            else:
                print(f"  {label}胜率: 暂无数据")
        levels = self.analytics.get_win_rate_by_opponent_level(pid)
        if levels:
            print("  按对手水平胜率:")
            for level, rate in levels.items():
                print(f"    {level}: {rate * 100:.2f}%")
        else:
            print("  按对手水平胜率: 暂无数据")

    def _show_heatmap(self):
        print("\n请选择游戏类型:")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  0. 返回")
        idx = self._choose_index("请选择: ", 2)
        if idx is None:
            return
        game_type = "gomoku" if idx == 0 else "xiangqi"
        heat = self.analytics.get_opening_heatmap(game_type)
        print()
        print(self.analytics.render_heatmap(game_type, heat))
        sequences = self.analytics.get_frequent_sequences(game_type=game_type)
        print("\n高频开局走法序列（前10步内，支持度>=2）:")
        if not sequences:
            print("  暂无满足条件的序列。")
        for pattern, support in sequences:
            print(f"  {' > '.join(pattern)}  (出现于 {support} 局)")

    def _export_csv(self):
        path = input(f"导出文件名（默认 {DEFAULT_EXPORT_PATH}）: ").strip() or DEFAULT_EXPORT_PATH
        try:
            self.analytics.export_csv(path)
        except OSError as exc:
            print(f"导出失败: {exc}")
            return
        print(f"分析结果已导出到: {os.path.abspath(path)}")

    # ---------------------------------------------------- configuration
    def system_config(self):
        while True:
            print("\n============ 系统配置 ============")
            print("1. 玩家管理")
            print("2. 棋盘显示风格切换")
            print("3. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = input("请输入功能编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效，请输入 0-3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.player_manager.list_players()
            print("\n当前玩家:")
            if not players:
                print("  （暂无玩家）")
            for p in players:
                print(f"  ID {p.player_id}: {p.name}")
            print("1. 新建玩家    2. 删除玩家    0. 返回")
            choice = input("请选择: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ").strip()
                player = self.player_manager.create_player(name)
                if player is None:
                    print("玩家名称无效（不能为空，且长度不超过 20 个字符）。")
                else:
                    print(f"已创建玩家 {player.name} (ID {player.player_id})。")
            elif choice == "2":
                raw = input("请输入要删除的玩家 ID: ").strip()
                if raw.isdigit() and self.player_manager.delete_player(int(raw)):
                    print("玩家已删除（历史对局记录保留）。")
                else:
                    print("删除失败：玩家不存在。")
            else:
                print("输入无效。")

    def _switch_style(self):
        current = self.config.get_board_style()
        print(f"\n当前棋盘显示风格: {STYLE_NAMES.get(current, current)}")
        print("1. 紧凑    2. 标准    3. 扩展    0. 返回")
        idx = self._choose_index("请选择: ", len(BOARD_STYLES))
        if idx is None:
            return
        style = BOARD_STYLES[idx]
        self.config.set_board_style(style)
        self.config.save()
        print(f"棋盘显示风格已切换为: {STYLE_NAMES[style]}")

    def _clear_all_data(self):
        confirm = input("该操作将清空所有对局、玩家与配置数据且不可恢复，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("系统数据已清空，已恢复为默认状态。")
