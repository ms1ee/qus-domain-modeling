"""Command line lobby: main menu, player management, settings and analysis entry points."""
from __future__ import annotations

import os
import time

from data.analytics import AnalyticsCenter, GAME_NAMES
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import BOARD_STYLES, ConfigManager, STORAGE_DIR

STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}


def read_choice(prompt, options):
    """Keep asking until the user enters one of the numeric options."""
    valid = set(options)
    while True:
        raw = input(prompt).strip()
        if raw.isdigit() and int(raw) in valid:
            return int(raw)
        print("输入无效，请输入菜单中的数字选项。")


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class Lobby:
    def __init__(self, config=None, db=None):
        self.config = config if config is not None else ConfigManager()
        self.db = db if db is not None else DatabaseManager(self.config.db_path)
        self.players = PlayerManager(self.db, max_players=self.config.max_players)
        self.analytics = AnalyticsCenter(self.db)

    # ----- main loop --------------------------------------------------------
    def run(self):
        print("=" * 44)
        print("        棋类对战与数据统计系统")
        print("=" * 44)
        self._report_unfinished()
        try:
            while True:
                print("\n========== 主菜单 ==========")
                print("1. 开始新对局")
                print("2. 继续对局")
                print("3. 查看历史数据")
                print("4. 数据分析中心")
                print("5. 退出系统")
                choice = read_choice("请选择功能 [1-5]: ", range(1, 6))
                if choice == 1:
                    self._start_new_battle()
                elif choice == 2:
                    self._continue_battle()
                elif choice == 3:
                    self._view_history()
                elif choice == 4:
                    self._analysis_center()
                else:
                    print("感谢使用，再见！")
                    break
        except (EOFError, KeyboardInterrupt):
            print("\n系统已退出。")
        finally:
            self.shutdown()

    def shutdown(self):
        self.config.save()
        self.db.close()

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 局未完成的对局（可能因上次异常退出），"
                  f"可在【继续对局】中恢复。")

    def _name_map(self):
        return {p.player_id: p.name for p in self.players.list_players()}

    def _run_game(self, game):
        result = game.play()
        if result == "suspended":
            print("对局已暂存，可通过【继续对局】恢复。")
        else:
            print("对局已结束，战绩已保存。")

    # ----- start new battle -------------------------------------------------
    def _start_new_battle(self):
        while True:
            print("\n---------- 开始新对局 ----------")
            print("1. 五子棋")
            print("2. 中国象棋")
            print("3. 玩家管理")
            print("4. 显示风格设置")
            print("5. 清空系统数据")
            print("0. 返回主菜单")
            choice = read_choice("请选择 [0-5]: ", range(6))
            if choice == 0:
                return
            if choice == 1:
                self._new_game("gomoku")
            elif choice == 2:
                self._new_game("xiangqi")
            elif choice == 3:
                self._player_management()
            elif choice == 4:
                self._display_settings()
            else:
                self._clear_data()

    def _new_game(self, game_type):
        if len(self.players.list_players()) < 2:
            print("至少需要两名玩家，请先在【玩家管理】中创建玩家。")
            return
        if game_type == "gomoku":
            label1, label2 = "黑方（先手）", "白方"
        else:
            label1, label2 = "红方（先手）", "黑方"
        first = self._select_player(f"选择{label1}")
        if first is None:
            return
        second = self._select_player(f"选择{label2}", exclude_id=first.player_id)
        if second is None:
            return
        if game_type == "gomoku":
            game = GomokuGame(first, second, self.db, self.config)
        else:
            game = XiangqiGame(first, second, self.db, self.config)
        self._run_game(game)

    def _select_player(self, title, exclude_id=None):
        players = [p for p in self.players.list_players() if p.player_id != exclude_id]
        if not players:
            print("没有可选择的玩家。")
            return None
        while True:
            print(title)
            for p in players:
                print(f"  {p.player_id}. {p.name}")
            raw = input("请输入玩家编号（0 取消）: ").strip()
            if raw == "0":
                return None
            if raw.isdigit():
                for p in players:
                    if p.player_id == int(raw):
                        return p
            print("无效的玩家编号，请重新输入。")

    # ----- continue battle --------------------------------------------------
    def _continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        names = self._name_map()
        print("\n未完成的对局：")
        for g in unfinished:
            print(f"  编号 {g['game_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{names.get(g['player1_id'], '未知')} vs {names.get(g['player2_id'], '未知')} | "
                  f"已走 {g['total_moves']} 步")
        raw = input("请输入要继续的对局编号（0 返回）: ").strip()
        if not raw.isdigit() or raw == "0":
            return
        record = next((g for g in unfinished if g["game_id"] == int(raw)), None)
        if record is None:
            print("未找到该未完成对局。")
            return
        p1 = self.players.get_player(record["player1_id"])
        p2 = self.players.get_player(record["player2_id"])
        if p1 is None or p2 is None:
            print("对局玩家信息缺失，无法恢复。")
            return
        if record["game_type"] == "gomoku":
            game = GomokuGame(p1, p2, self.db, self.config)
        else:
            game = XiangqiGame(p1, p2, self.db, self.config)
        try:
            game.resume_from_record(record["game_id"], record["move_sequence"])
        except ValueError as exc:
            print(f"恢复失败：{exc}")
            return
        print("对局已恢复。")
        self._run_game(game)

    # ----- history ------------------------------------------------------------
    def _view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self._name_map()
        print("\n编号 | 类型 | 对局双方 | 开始时间 | 结束时间 | 总步数 | 胜者 | 状态 | 关键走法序列")
        for g in games:
            if g["winner_id"] is not None:
                winner = names.get(g["winner_id"], "未知")
            elif g["status"] == "finished":
                winner = "平局"
            else:
                winner = "-"
            status = "已结束" if g["status"] == "finished" else "未完成"
            seq = g["move_sequence"] or ""
            preview = seq[:40] + ("..." if len(seq) > 40 else "")
            print(f"{g['game_id']} | {GAME_NAMES.get(g['game_type'], g['game_type'])} | "
                  f"{names.get(g['player1_id'], '未知')} vs {names.get(g['player2_id'], '未知')} | "
                  f"{_fmt_time(g['start_time'])} | {_fmt_time(g['end_time'])} | "
                  f"{g['total_moves']} | {winner} | {status} | {preview}")

    # ----- player management --------------------------------------------------
    def _player_management(self):
        while True:
            print("\n---------- 玩家管理 ----------")
            print("1. 创建玩家")
            print("2. 删除玩家")
            print("3. 查看玩家列表")
            print("0. 返回")
            choice = read_choice("请选择 [0-3]: ", range(4))
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称（1-16 个字符）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长、已存在，或玩家数量已达上限。")
                else:
                    print(f"玩家 {player.name} 创建成功，编号 {player.player_id}。")
            elif choice == 2:
                raw = input("请输入要删除的玩家编号: ").strip()
                if not raw.isdigit():
                    print("无效的玩家编号。")
                    continue
                pid = int(raw)
                if self.players.get_player(pid) is None:
                    print("未找到该玩家。")
                    continue
                if input("确认删除该玩家？输入 YES 确认: ").strip() == "YES":
                    self.players.delete_player(pid)
                    print("玩家已删除（其历史对局记录保留）。")
            else:
                players = self.players.list_players()
                if not players:
                    print("暂无玩家。")
                for p in players:
                    print(f"  {p.player_id}. {p.name}")

    # ----- settings and data ---------------------------------------------------
    def _display_settings(self):
        print("\n---------- 显示风格设置 ----------")
        print(f"当前风格：{STYLE_NAMES.get(self.config.board_style, self.config.board_style)}")
        print("1. 紧凑 (compact)")
        print("2. 标准 (standard)")
        print("3. 扩展 (expanded)")
        print("0. 返回")
        choice = read_choice("请选择 [0-3]: ", range(4))
        if choice == 0:
            return
        style = ["compact", "standard", "expanded"][choice - 1]
        self.config.set_board_style(style)
        self.config.save()
        print(f"已切换为 {STYLE_NAMES[style]} 显示风格。")

    def _clear_data(self):
        print("警告：此操作将删除所有玩家和对局数据，并恢复默认配置。")
        if input("输入 YES 确认清空: ").strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        self.config.save()
        print("系统数据已清空，配置已恢复默认。")

    # ----- data analysis center -------------------------------------------------
    def _analysis_center(self):
        while True:
            print("\n---------- 数据分析中心 ----------")
            print("1. 近7日对战频率排行")
            print("2. 胜率统计（按游戏类型）")
            print("3. 胜率统计（周/月）")
            print("4. 胜率统计（按对手水平）")
            print("5. 高频走法序列与开局热力图")
            print("6. 导出分析结果为 CSV")
            print("0. 返回主菜单")
            choice = read_choice("请选择 [0-6]: ", range(7))
            if choice == 0:
                return
            if choice == 1:
                ranking = self.analytics.get_activity_ranking(7)
                if not ranking:
                    print("近7日暂无对战记录。")
                else:
                    print("排名 | 玩家 | 对战次数")
                    for rank, (name, count) in enumerate(ranking, 1):
                        print(f"{rank:>4} | {name} | {count}")
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_period_win_rate()
            elif choice == 4:
                self._show_opponent_level()
            elif choice == 5:
                self._show_sequences()
            else:
                self._export()

    def _show_win_rate(self):
        player = self._select_player("选择玩家")
        if player is None:
            return
        print(f"{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id):.2%}")
        for game_type, label in GAME_NAMES.items():
            rate = self.analytics.get_win_rate(player.player_id, game_type)
            print(f"  {label}: {rate:.2%}")

    def _show_period_win_rate(self):
        player = self._select_player("选择玩家")
        if player is None:
            return
        print("1. 按周  2. 按月")
        period = "weekly" if read_choice("请选择 [1-2]: ", (1, 2)) == 1 else "monthly"
        rates = self.analytics.get_win_rate_by_period(player.player_id, period)
        if not rates:
            print("暂无已完成的对局。")
        for label, rate in rates.items():
            print(f"  {label}: {rate:.2%}")

    def _show_opponent_level(self):
        player = self._select_player("选择玩家")
        if player is None:
            return
        rates = self.analytics.get_win_rate_by_opponent_level(player.player_id)
        if not rates:
            print("暂无已完成的对局。")
        for level, rate in rates.items():
            print(f"  对手{level}: {rate:.2%}")

    def _show_sequences(self):
        for game_type in ("gomoku", "xiangqi"):
            print(f"\n[{GAME_NAMES[game_type]}] 高频开局走法序列（长度2-3，支持度>=2）：")
            patterns = self.analytics.get_frequent_sequences(game_type, length=3, min_support=2)
            if not patterns:
                print("  暂无满足条件的序列。")
            for pattern, support in patterns[:10]:
                print(f"  {' -> '.join(pattern)}  (支持度 {support})")
        print()
        print(self.analytics.get_opening_heatmap("gomoku"))
        print()
        print(self.analytics.get_opening_heatmap("xiangqi"))

    def _export(self):
        default_path = os.path.join(STORAGE_DIR, "analysis_export.csv")
        raw = input(f"请输入导出路径（回车默认 {default_path}）: ").strip()
        path = raw or default_path
        try:
            self.analytics.export_csv(path, days=7)
            print(f"分析结果已导出至：{path}")
        except OSError as exc:
            print(f"导出失败：{exc}")
