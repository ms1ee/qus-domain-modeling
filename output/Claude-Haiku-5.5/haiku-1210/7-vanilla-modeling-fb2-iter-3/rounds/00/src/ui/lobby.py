"""Command line lobby: main menu, battle entry, history, analysis centre and system configuration."""

import os
import time
from datetime import datetime

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import Player, PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import DISPLAY_STYLE_NAMES, DISPLAY_STYLES, EXPORT_DIR, ConfigManager

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
RESULT_NAMES = {"win": "胜负已分", "draw": "和棋", "forfeit": "认输"}
STATUS_NAMES = {"in_progress": "进行中", "finished": "已结束"}


def format_time(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S")


class Lobby:
    """Top-level text interface."""

    def __init__(self, db_manager, config_manager):
        self.db = db_manager
        self.config = config_manager
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ------------------------------------------------------------ main
    def run(self):
        self._notify_unfinished()
        while True:
            self._print_menu()
            choice = input("请输入功能编号 [1-5]（输入 c 进入系统配置）: ").strip()
            if choice == "1":
                self.start_new_battle()
            elif choice == "2":
                self.continue_battle()
            elif choice == "3":
                self.view_history()
            elif choice == "4":
                self.analysis_center()
            elif choice == "5":
                self._exit()
                break
            elif choice.lower() == "c":
                self.system_config()
            else:
                print("输入无效，请输入 1 到 5 之间的数字。")

    def _print_menu(self):
        print()
        print("=" * 44)
        print("  棋类对战与数据统计系统 (Board Game Battle System)")
        print("=" * 44)
        print("  1. 开始新对局 (Start New Battle)")
        print("  2. 继续对局 (Continue Battle)")
        print("  3. 查看历史数据 (View Historical Data)")
        print("  4. 数据分析中心 (Data Analysis Center)")
        print("  5. 退出系统 (Exit System)")
        print("  (输入 c 进入系统配置 / System Configuration)")
        print("-" * 44)

    def _notify_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过“继续对局”恢复。")

    def _exit(self):
        unfinished = len(self.db.get_unfinished_games())
        self.config.set("last_exit_time", int(time.time()))
        print(f"未完成对局已保存（{unfinished} 场）。系统已退出，再见！")

    # ----------------------------------------------------- helpers
    def _name_map(self):
        return {row["player_id"]: row["name"] for row in self.db.list_players()}

    def _player_or_stub(self, player_id):
        player = self.players.get_player(player_id)
        return player if player is not None else Player(player_id, str(player_id))

    def _choose_player(self, exclude_id=None):
        players = self.players.list_players()
        if not players:
            print("当前没有玩家，请先在系统配置中创建玩家。")
            return None
        self._print_players(players)
        while True:
            text = input("请选择玩家编号（0 返回）: ").strip()
            if text == "0":
                return None
            if not text.isdigit() or not (1 <= int(text) <= len(players)):
                print("输入无效，请输入列表中的编号。")
                continue
            player = players[int(text) - 1]
            if exclude_id is not None and player.player_id == exclude_id:
                print("两名玩家不能相同，请重新选择。")
                continue
            return player

    @staticmethod
    def _print_players(players):
        print("-" * 40)
        for idx, p in enumerate(players, 1):
            print(f"  {idx}. {p.name}  (ID: {p.player_id}, 等级: {p.level})")
        print(f"  玩家数量: {len(players)}/10")
        print("-" * 40)

    # --------------------------------------------------- battles
    def start_new_battle(self):
        print("请选择棋类: 1. 五子棋 (Gomoku)  2. 中国象棋 (Xiangqi)  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效，请输入 0、1 或 2。")
            return
        print("请选择先手（黑/红）玩家:")
        player1 = self._choose_player()
        if player1 is None:
            return
        print("请选择后手（白/黑）玩家:")
        player2 = self._choose_player(exclude_id=player1.player_id)
        if player2 is None:
            return
        try:
            if choice == "1":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            result = game.start()
            print(f"对局结束，结果: {RESULT_NAMES.get(result, result)}")
        except KeyboardInterrupt:
            print("\n对局已中断，数据已保存，可通过“继续对局”恢复。")

    def continue_battle(self):
        rows = self.db.get_unfinished_games()
        if not rows:
            print("没有未完成的对局。")
            return
        print("未完成的对局:")
        names = self._name_map()
        for idx, g in enumerate(rows, 1):
            print(
                f"  {idx}. #{g['game_id']} {GAME_NAMES.get(g['game_type'], g['game_type'])} "
                f"{names.get(g['player1_id'], g['player1_id'])} vs "
                f"{names.get(g['player2_id'], g['player2_id'])} "
                f"已走 {g['total_moves']} 步 开始于 {format_time(g['start_time'])}"
            )
        text = input("请选择要继续的对局编号（0 返回）: ").strip()
        if text == "0" or not text.isdigit() or not (1 <= int(text) <= len(rows)):
            if text != "0":
                print("输入无效，请输入列表中的编号。")
            return
        record = rows[int(text) - 1]
        player1 = self._player_or_stub(record["player1_id"])
        player2 = self._player_or_stub(record["player2_id"])
        try:
            if record["game_type"] == "gomoku":
                game = GomokuGame(player1, player2, self.db, self.config)
            else:
                game = XiangqiGame(player1, player2, self.db, self.config)
            result = game.resume(record)
            print(f"对局结束，结果: {RESULT_NAMES.get(result, result)}")
        except ValueError as exc:
            print(f"恢复对局失败: {exc}")
        except KeyboardInterrupt:
            print("\n对局已中断，数据已保存，可再次继续。")

    # ---------------------------------------------------- history
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("-" * 110)
        print(
            f"{'编号':>4} {'类型':<8} {'玩家1':<10} {'玩家2':<10} {'开始时间':<19} "
            f"{'结束时间':<19} {'步数':>4} {'结果':<8} {'状态':<6}"
        )
        print("-" * 110)
        for g in games:
            result = RESULT_NAMES.get(g["victory_result"] or "", "-")
            print(
                f"{g['game_id']:>4} {GAME_NAMES.get(g['game_type'], g['game_type']):<8} "
                f"{names.get(g['player1_id'], g['player1_id']):<10} "
                f"{names.get(g['player2_id'], g['player2_id']):<10} "
                f"{format_time(g['start_time']):<19} {format_time(g['end_time']):<19} "
                f"{g['total_moves']:>4} {result:<8} {STATUS_NAMES.get(g['status'], g['status']):<6}"
            )
        text = input("输入对局编号查看详情（直接回车返回）: ").strip()
        if not text:
            return
        if not text.isdigit():
            print("输入无效。")
            return
        game = self.db.get_game(int(text))
        if game is None:
            print("未找到该对局。")
            return
        print("-" * 60)
        print(f"对局编号: {game['game_id']}")
        print(f"棋类: {GAME_NAMES.get(game['game_type'], game['game_type'])}")
        print(f"玩家: {names.get(game['player1_id'], game['player1_id'])} vs "
              f"{names.get(game['player2_id'], game['player2_id'])}")
        print(f"开始: {format_time(game['start_time'])}  结束: {format_time(game['end_time'])}")
        print(f"总步数: {game['total_moves']}")
        winner = game["winner_id"]
        print(f"胜者: {names.get(winner, winner) if winner else '-'}")
        print(f"结果: {RESULT_NAMES.get(game['victory_result'] or '', '-')}")
        print(f"状态: {STATUS_NAMES.get(game['status'], game['status'])}")
        print(f"关键走法: {game['key_move_sequence'] or '-'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{format_time(log['timestamp'])}] {log['operation']} {log['detail']}")
        print("-" * 60)

    # -------------------------------------------------- analysis
    def analysis_center(self):
        while True:
            print()
            print("数据分析中心 (Data Analysis Center)")
            print("  1. 7日对战频次排行 (Activity Ranking)")
            print("  2. 胜率统计 (Win Rate)")
            print("  3. 开局热力图与高频序列 (Opening Heatmap & Patterns)")
            print("  4. 导出分析结果 CSV (Export)")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_menu()
            else:
                print("输入无效，请输入 0 到 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("暂无玩家数据。")
            return
        print("最近7天对战频次排行:")
        for rank, (name, count) in enumerate(ranking, 1):
            print(f"  第{rank}名  {name:<12} 对局数: {count}")

    def _show_win_rates(self):
        pid = self._choose_player()
        if pid is None:
            return
        pid = pid.player_id
        overall = self.analytics.get_win_rate(pid)
        print(f"总胜率: {overall * 100:.1f}%")
        by_type = self.analytics.get_win_rate_by_game_type(pid)
        if not by_type:
            print("暂无已结束的对局数据。")
            return
        for game_type, rate in by_type.items():
            print(f"  {GAME_NAMES[game_type]} 胜率: {rate * 100:.1f}%")
        for period in ("weekly", "monthly"):
            data = self.analytics.get_win_rate_by_period(pid, period)
            label = "周" if period == "weekly" else "月"
            for key, rate in data.items():
                print(f"  {label}度 {key} 胜率: {rate * 100:.1f}%")
        for level, rate in self.analytics.get_win_rate_by_opponent_level(pid).items():
            print(f"  对手等级 {level} 胜率: {rate * 100:.1f}%")

    def _choose_game_type(self):
        print("请选择棋类: 1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        return {"1": "gomoku", "2": "xiangqi"}.get(choice)

    def _show_heatmap(self):
        game_type = self._choose_game_type()
        if game_type is None:
            return
        _, text = self.analytics.get_opening_heatmap(game_type, 10)
        print(text)
        patterns = self.analytics.mine_sequence_patterns(game_type, min_support=2, max_length=3)
        if not patterns:
            print("暂无足够的对局数据进行序列模式挖掘。")
            return
        print("高频开局序列模式 (Top 10):")
        for p in patterns[:10]:
            print(f"  {p['patternId']}  {p['sequence']:<24} 支持度: {p['support']}")

    def _export_menu(self):
        print("导出内容: 1. 7日对战频次排行  2. 胜率统计  3. 高频序列模式  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice not in ("1", "2", "3"):
            if choice != "0":
                print("输入无效。")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            if choice == "1":
                path = os.path.join(EXPORT_DIR, f"activity_ranking_{stamp}.csv")
                self.analytics.export_activity_ranking(path, 7)
            elif choice == "2":
                path = os.path.join(EXPORT_DIR, f"win_rates_{stamp}.csv")
                self.analytics.export_win_rates(path)
            else:
                game_type = self._choose_game_type()
                if game_type is None:
                    return
                path = os.path.join(EXPORT_DIR, f"sequence_patterns_{game_type}_{stamp}.csv")
                self.analytics.export_sequence_patterns(path, game_type)
            print(f"分析结果已导出为 CSV: {path}")
        except OSError as exc:
            print(f"导出失败: {exc}")

    # ------------------------------------------------- configuration
    def system_config(self):
        while True:
            print()
            print("系统配置 (System Configuration)")
            print("  1. 玩家管理 (Player Management)")
            print("  2. 棋盘显示样式 (Board Display Style)")
            print("  3. 清空所有数据 (Clear All Data)")
            print("  0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._choose_display_style()
            elif choice == "3":
                self._clear_all()
            else:
                print("输入无效，请输入 0 到 3 之间的数字。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print()
            if players:
                self._print_players(players)
            else:
                print("当前没有玩家。")
            print("  1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称（最多20字符）: ")
                if len(self.players.list_players()) >= 10:
                    print("创建失败：玩家数量已达到上限 10 人。")
                    continue
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、已存在或超过长度限制。")
                else:
                    print(f"玩家创建成功: {player.name} (ID: {player.player_id})")
            elif choice == "2":
                player = self._choose_player()
                if player is None:
                    continue
                confirm = input(f"确认删除玩家 {player.name}? (y/n): ").strip().lower()
                if confirm == "y":
                    if self.players.delete_player(player.player_id):
                        print("玩家已删除（历史对局记录保留）。")
                    else:
                        print("删除失败。")
            else:
                print("输入无效。")

    def _choose_display_style(self):
        print("棋盘显示样式: 1. 紧凑 (compact)  2. 标准 (standard)  3. 扩展 (expanded)  0. 返回")
        choice = input("请输入编号: ").strip()
        mapping = {"1": DISPLAY_STYLES[0], "2": DISPLAY_STYLES[1], "3": DISPLAY_STYLES[2]}
        if choice == "0":
            return
        if choice not in mapping:
            print("输入无效。")
            return
        self.config.set_display_style(mapping[choice])
        print(f"棋盘显示样式已切换为: {DISPLAY_STYLE_NAMES[mapping[choice]]}")

    def _clear_all(self):
        confirm = input("此操作将删除全部玩家与对局数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset()
        print("所有数据已清空，系统已恢复默认状态。")


def main():
    config = ConfigManager()
    db = DatabaseManager(config.db_path)
    try:
        Lobby(db, config).run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")
    finally:
        db.close()
