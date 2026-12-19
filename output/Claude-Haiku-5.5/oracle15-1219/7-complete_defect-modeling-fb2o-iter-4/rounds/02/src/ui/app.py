"""Interactive application controller wiring menus to game, data and analytics modules."""
import os
import time

from data.analytics import AnalyticsCenter
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from ui.menu import MainMenu, read_choice
from utils.config import (DEFAULT_DB_PATH, DISPLAY_STYLE_NAMES, DISPLAY_STYLES,
                          EXPORT_DIR, ConfigManager)

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(timestamp))


class App:
    def __init__(self, db_path=None, config_path=None):
        self.config = ConfigManager(config_path)
        self.db = DatabaseManager(db_path or DEFAULT_DB_PATH)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)
        self.menu = MainMenu()

    # ----- entry -----
    def run(self):
        try:
            unfinished = self.db.get_unfinished_games()
            if unfinished or not self.config.clean_exit:
                print(f"检测到未完成对局 {len(unfinished)} 场，可通过“继续对局”恢复。")
            self.config.mark_running()
            while True:
                self.menu.show()
                choice = self.menu.read_selection()
                if choice == 0:
                    self.config_menu()
                elif choice == 1:
                    self.start_new_battle()
                elif choice == 2:
                    self.continue_battle()
                elif choice == 3:
                    self.view_history()
                elif choice == 4:
                    self.analysis_center()
                elif choice == 5:
                    print("感谢使用，再见！")
                    break
        except (KeyboardInterrupt, EOFError):
            print("\n程序已退出。")
        finally:
            self.config.mark_clean_exit()
            self.db.close()

    # ----- helpers -----
    def _select_player(self, title, exclude=None):
        players = [p for p in self.players.list_players()
                   if exclude is None or p.player_id != exclude.player_id]
        if not players:
            print("没有可选择的玩家，请先在系统配置中创建玩家。")
            return None
        print(title)
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name} ({player.player_id})")
        choice = read_choice("请输入玩家编号: ", range(1, len(players) + 1))
        return players[choice - 1]

    def _report_result(self, game, status):
        if status == "suspended":
            print("对局已暂存，可通过“继续对局”恢复。")
        elif game.finished:
            print(f"对局结束: {game.result_text}")

    # ----- battles -----
    def start_new_battle(self):
        print("\n请选择游戏类型:")
        print("  1. 五子棋")
        print("  2. 中国象棋")
        print("  0. 返回")
        choice = read_choice("请选择: ", {0, 1, 2})
        if choice == 0:
            return
        game_type = "gomoku" if choice == 1 else "xiangqi"
        if self.players.count_players() < 2:
            print("至少需要两名玩家，请先在系统配置中创建玩家。")
            return
        player1 = self._select_player("选择玩家1（五子棋执黑 / 象棋执红）")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        status = game.play()
        self._report_result(game, status)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有未完成的对局。")
            return
        print("未完成对局:")
        for index, row in enumerate(unfinished, start=1):
            print(f"  {index}. #{row['game_id']} {GAME_NAMES.get(row['game_type'], row['game_type'])} "
                  f"开始于 {_fmt_time(row['start_time'])} 已走 {row['total_moves']} 步")
        choice = read_choice("请选择要继续的对局编号: ", range(1, len(unfinished) + 1))
        row = unfinished[choice - 1]
        player1 = self.players.get_player(row["player1_id"])
        player2 = self.players.get_player(row["player2_id"])
        if player1 is None or player2 is None:
            print("对局玩家数据缺失，无法恢复。")
            return
        game = GAME_CLASSES[row["game_type"]](player1, player2, self.db, self.config)
        try:
            game.resume(row["game_id"], self.db.load_moves(row["game_id"]))
        except ValueError as error:
            print(f"恢复失败: {error}")
            return
        status = game.play()
        self._report_result(game, status)

    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = {p.player_id: p.name for p in self.players.list_players()}
        print(f"\n{'ID':<5}{'类型':<8}{'玩家1':<12}{'玩家2':<12}{'开始时间':<18}{'结束时间':<18}"
              f"{'步数':<6}{'结果':<12}{'状态'}")
        for g in games:
            if g["winner_id"]:
                result = f"{names.get(g['winner_id'], g['winner_id'])} 胜"
            elif g["status"] == "finished":
                result = "平局/无"
            else:
                result = "-"
            status = "已结束" if g["status"] == "finished" else "未完成"
            print(f"{g['game_id']:<5}{GAME_NAMES.get(g['game_type'], g['game_type']):<8}"
                  f"{names.get(g['player1_id'], g['player1_id']):<12}"
                  f"{names.get(g['player2_id'], g['player2_id']):<12}"
                  f"{_fmt_time(g['start_time']):<18}{_fmt_time(g['end_time']):<18}"
                  f"{g['total_moves']:<6}{result:<12}{status}")
            if g["move_sequence"]:
                print(f"      关键走法序列: {g['move_sequence'][:80]}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n----- 数据分析中心 -----")
            print("  1. 近7日对局活跃度排行")
            print("  2. 胜率统计（按游戏类型）")
            print("  3. 胜率统计（按周/月与对手等级）")
            print("  4. 高频开局序列与开局热力图")
            print("  5. 导出分析结果(CSV)")
            print("  0. 返回主菜单")
            choice = read_choice("请选择: ", {0, 1, 2, 3, 4, 5})
            if choice == 0:
                return
            if choice == 1:
                ranking = self.analytics.get_activity_ranking()
                if not ranking:
                    print("近7日暂无对局记录。")
                for index, (name, count) in enumerate(ranking, start=1):
                    print(f"  第{index}名: {name}  对局次数 {count}")
            elif choice == 2:
                player = self._select_player("选择玩家")
                if player is None:
                    continue
                for game_type, label in ((None, "全部"), ("gomoku", "五子棋"), ("xiangqi", "中国象棋")):
                    rate = self.analytics.get_win_rate(player.player_id, game_type)
                    print(f"  {label} 胜率: {rate:.2%}")
            elif choice == 3:
                player = self._select_player("选择玩家")
                if player is None:
                    continue
                for period in ("weekly", "monthly"):
                    print(f"  按{'周' if period == 'weekly' else '月'}统计:")
                    for key, rate in self.analytics.get_win_rate_by_period(player.player_id, period).items():
                        print(f"    {key}: {rate:.2%}")
                print("  按对手等级统计:")
                for level, rate in self.analytics.get_win_rate_by_opponent_level(player.player_id).items():
                    label = {"novice": "新手", "intermediate": "进阶", "expert": "高手"}[level]
                    print(f"    {label}: {rate:.2%}")
            elif choice == 4:
                patterns = self.analytics.get_opening_patterns()
                print("高频开局序列（五子棋前10手，连续子序列）:")
                if not patterns:
                    print("  暂无满足支持度的序列。")
                for pattern in patterns[:20]:
                    print(f"  {pattern.sequence}  支持度={pattern.support}  频率={pattern.frequency:.2%}")
                print(self.analytics.get_opening_heatmap().ascii_output)
            elif choice == 5:
                print("导出类型: 1. 活跃度排行  2. 胜率  3. 高频序列")
                kind_choice = read_choice("请选择: ", {1, 2, 3})
                kind = {1: "activity", 2: "win_rate", 3: "patterns"}[kind_choice]
                file_path = os.path.join(EXPORT_DIR, f"{kind}_{int(time.time())}.csv")
                exported = self.analytics.export_csv(kind, file_path)
                print(f"已导出: {exported.file_path}")

    # ----- system configuration -----
    def config_menu(self):
        while True:
            print("\n----- 系统配置 -----")
            print(f"  1. 显示样式切换（当前: {DISPLAY_STYLE_NAMES[self.config.display_style]}）")
            print("  2. 玩家管理")
            print("  3. 清空全部数据")
            print("  0. 返回主菜单")
            choice = read_choice("请选择: ", {0, 1, 2, 3})
            if choice == 0:
                return
            if choice == 1:
                self._change_style()
            elif choice == 2:
                self._player_menu()
            elif choice == 3:
                self._clear_all()

    def _change_style(self):
        print("显示样式: 1. 紧凑(compact)  2. 标准(standard)  3. 展开(expanded)")
        choice = read_choice("请选择: ", {1, 2, 3})
        style = DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        print(f"显示样式已切换为: {DISPLAY_STYLE_NAMES[style]}")

    def _player_menu(self):
        while True:
            print("\n----- 玩家管理 -----")
            for player in self.players.list_players():
                print(f"  {player.player_id}  {player.name}")
            print("  1. 创建玩家")
            print("  2. 删除玩家")
            print("  0. 返回")
            choice = read_choice("请选择: ", {0, 1, 2})
            if choice == 0:
                return
            if choice == 1:
                name = input("请输入玩家名称(1-20字符): ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                else:
                    print(f"创建成功: {player.player_id} {player.name}")
            elif choice == 2:
                player_id = input("请输入要删除的玩家ID: ").strip()
                if self.players.delete_player(player_id):
                    print("玩家已删除。")
                else:
                    print("未找到该玩家。")

    def _clear_all(self):
        confirm = input("此操作将清空全部数据并恢复默认设置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消清空操作。")
            return
        self.db.clear_all()
        self.config.reset_to_default()
        print("所有数据已清空，系统已恢复默认状态。")
