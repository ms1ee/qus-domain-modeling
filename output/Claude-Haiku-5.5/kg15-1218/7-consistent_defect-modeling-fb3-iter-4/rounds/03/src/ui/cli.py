"""Command line lobby: main menu, battle flows, history, analysis and system configuration."""
import time

from data.analytics import AnalyticsCenter
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES

GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STYLE_NAMES = {"compact": "紧凑", "standard": "标准", "expanded": "扩展"}
MAIN_MENU = (
    "1. 开始新对局",
    "2. 继续对局",
    "3. 查看历史数据",
    "4. 数据分析中心",
    "5. 退出系统",
)


def _fmt_time(timestamp):
    if not timestamp:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class LobbyApp:
    """Top-level interactive application."""

    def __init__(self, db_manager, config_manager=None):
        self.db = db_manager
        self.config = config_manager or ConfigManager()
        self.players = PlayerManager(db_manager)
        self.analytics = AnalyticsCenter(db_manager)

    # ----- main loop -----
    def run(self):
        self._recover_unfinished()
        while True:
            print("\n========== 棋类对战与数据统计系统 ==========")
            for item in MAIN_MENU:
                print(item)
            print("（输入 c 进入系统配置）")
            choice = input("请输入选项编号: ").strip()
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
            else:
                print("输入无效，请输入 1-5 之间的数字。")

    def _recover_unfinished(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            return
        for game in unfinished:
            self.db.log_operation(game["game_id"], "recovery", time.time(),
                                  "启动时检测到未完成对局，已恢复至最近缓存点")
        print(f"检测到 {len(unfinished)} 场未完成对局，可在「继续对局」中恢复。")

    # ----- battles -----
    def _select_player(self, label, exclude_id=None):
        while True:
            players = self.players.list_players()
            print(f"\n选择{label}:")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  n. 新建玩家    0. 返回")
            choice = input("请输入编号: ").strip().lower()
            if choice == "0":
                return None
            if choice == "n":
                name = input("请输入新玩家名称（最多12个字符，不可重复）: ")
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称为空、过长或已存在。")
                    continue
                if self.players.player_count() > self.config.get_max_stored_profiles():
                    print(f"提示：玩家档案已超过建议存储上限 {self.config.get_max_stored_profiles()}。")
                print(f"已创建玩家 {player.name}（ID: {player.player_id}）")
                return player
            if choice.isdigit() and 1 <= int(choice) <= len(players):
                player = players[int(choice) - 1]
                if exclude_id is not None and player.player_id == exclude_id:
                    print("两名玩家不能相同，请重新选择。")
                    continue
                return player
            print("输入无效，请重新选择。")

    def start_new_battle(self):
        print("\n1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请选择游戏类型: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        player1 = self._select_player("玩家1（先手）")
        if player1 is None:
            return
        player2 = self._select_player("玩家2", exclude_id=player1.player_id)
        if player2 is None:
            return
        if choice == "1":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        game.start()

    def continue_battle(self):
        unfinished = self.db.list_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        names = self.db.player_name_map()
        print("\n未完成对局:")
        for index, game in enumerate(unfinished, start=1):
            print(f"  {index}. [#{game['game_id']}] {GAME_NAMES.get(game['game_type'], game['game_type'])} "
                  f"{names.get(game['player1_id'], '?')} vs {names.get(game['player2_id'], '?')} "
                  f"已走 {game['total_moves']} 手 开始于 {_fmt_time(game['start_time'])}")
        print("  0. 返回")
        choice = input("请选择对局编号: ").strip()
        if choice == "0":
            return
        if not (choice.isdigit() and 1 <= int(choice) <= len(unfinished)):
            print("输入无效。")
            return
        record = unfinished[int(choice) - 1]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("玩家数据缺失，无法恢复该对局。")
            return
        if record["game_type"] == "gomoku":
            game = GomokuGame(player1, player2, self.db, self.config)
        else:
            game = XiangqiGame(player1, player2, self.db, self.config)
        tokens = record["move_sequence"].split()
        try:
            game.resume(record["game_id"], tokens)
        except ValueError as error:
            print(str(error))

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对局记录。")
            return
        names = self.db.player_name_map()
        print(f"\n{'ID':>4} {'类型':<8} {'玩家1':<12} {'玩家2':<12} {'开始时间':<20} "
              f"{'结束时间':<20} {'手数':>4} {'胜者':<12} {'状态'}")
        for game in games:
            winner = names.get(game["winner_id"], "-") if game["winner_id"] else "-"
            print(f"{game['game_id']:>4} {GAME_NAMES.get(game['game_type'], game['game_type']):<8} "
                  f"{names.get(game['player1_id'], '?'):<12} {names.get(game['player2_id'], '?'):<12} "
                  f"{_fmt_time(game['start_time']):<20} {_fmt_time(game['end_time']):<20} "
                  f"{game['total_moves']:>4} {winner:<12} {game['status']}")
            key_moves = game["move_sequence"].split()[:10]
            if key_moves:
                print(f"       关键走法: {' '.join(key_moves)}")

    # ----- analysis -----
    def analysis_center(self):
        while True:
            print("\n========== 数据分析中心 ==========")
            print("1. 近7天对局频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果(CSV)")
            print("0. 返回")
            choice = input("请输入选项编号: ").strip()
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
            print("近7天没有对局记录。")
            return
        print("\n近7天对局频率排行（滑动窗口）:")
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"  第{rank}名  {name:<12} 对局次数: {count}")

    def _pick_player(self):
        players = self.players.list_players()
        if not players:
            print("暂无玩家数据。")
            return None
        for index, player in enumerate(players, start=1):
            print(f"  {index}. {player.name} ({player.player_id})")
        choice = input("请选择玩家编号(0返回): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(players):
            return players[int(choice) - 1]
        return None

    def _show_win_rate(self):
        player = self._pick_player()
        if player is None:
            return
        print(f"\n{player.name} 总胜率: {self.analytics.get_win_rate(player.player_id) * 100:.1f}%")
        stats = self.analytics.get_win_rate_statistics(player.player_id, "monthly")
        if not stats:
            print("暂无已完成的对局统计。")
            return
        print(f"{'游戏':<8} {'周期':<10} {'对手等级':<12} {'胜':>4} {'总局':>4} {'胜率':>8}")
        for stat in stats:
            print(f"{GAME_NAMES.get(stat['gameType'], stat['gameType']):<8} {stat['periodType']:<10} "
                  f"{stat['opponentLevel']:<12} {stat['wins']:>4} {stat['totalGames']:>4} "
                  f"{stat['winRate'] * 100:>7.1f}%")

    def _show_heatmap(self):
        print("1. 五子棋  2. 中国象棋")
        choice = input("请选择游戏类型: ").strip()
        if choice not in ("1", "2"):
            print("输入无效。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(f"\n{GAME_NAMES[game_type]} 开局热力图:")
        print(heatmap["asciiOutput"])
        patterns = self.analytics.mine_sequence_patterns(game_type)
        print("\n高频走法序列:")
        if not patterns:
            print("  暂无满足支持度阈值的序列。")
        for pattern in patterns:
            print(f"  {pattern['sequence']}  (支持度: {pattern['support']})")

    def _export_csv(self):
        print("1. 活跃度排行  2. 玩家胜率  3. 高频走法序列")
        choice = input("请选择导出内容: ").strip()
        report_types = {"1": "activity", "2": "winrate", "3": "sequences"}
        if choice not in report_types:
            print("输入无效。")
            return
        file_name = input("请输入导出文件名（默认 analysis_export.csv）: ").strip()
        file_name = file_name or "analysis_export.csv"
        if not file_name.lower().endswith(".csv"):
            file_name += ".csv"
        try:
            path = self.analytics.export_report_csv(file_name, report_types[choice])
            print(f"导出完成：{path}")
        except OSError as error:
            print(f"导出失败：{error}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n========== 系统配置 ==========")
            print("1. 玩家管理")
            print("2. 切换棋盘显示模式")
            print("3. 清空全部数据")
            print("0. 返回")
            choice = input("请输入选项编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                self._manage_players()
            elif choice == "2":
                self._switch_display_style()
            elif choice == "3":
                self._clear_all_data()
            else:
                print("输入无效。")

    def _manage_players(self):
        while True:
            players = self.players.list_players()
            print(f"\n当前玩家档案（{len(players)} 个，建议上限 {self.config.get_max_stored_profiles()}）:")
            for index, player in enumerate(players, start=1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("1. 创建玩家  2. 删除玩家  0. 返回")
            choice = input("请输入选项编号: ").strip()
            if choice == "0":
                return
            if choice == "1":
                name = input("请输入玩家名称: ")
                player = self.players.create_player(name)
                print(f"已创建 {player.name}（ID: {player.player_id}）" if player
                      else "创建失败：名称为空、过长或已存在。")
            elif choice == "2":
                index = input("请输入要删除的编号: ").strip()
                if index.isdigit() and 1 <= int(index) <= len(players):
                    target = players[int(index) - 1]
                    if self.players.delete_player(target.player_id):
                        print(f"已删除玩家 {target.name}。")
                else:
                    print("输入无效。")
            else:
                print("输入无效。")

    def _switch_display_style(self):
        print("\n棋盘显示模式:")
        styles = list(DISPLAY_STYLES)
        for index, style in enumerate(styles, start=1):
            print(f"  {index}. {STYLE_NAMES[style]} ({style})")
        print(f"当前模式: {STYLE_NAMES.get(self.config.get_board_display_style())}")
        choice = input("请选择编号(0返回): ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(styles):
            if self.config.set_board_display_style(styles[int(choice) - 1]):
                print("显示模式已切换。")
            else:
                print("切换失败。")
        elif choice != "0":
            print("输入无效。")

    def _clear_all_data(self):
        confirm = input("此操作将删除全部对局与玩家数据并恢复默认配置，输入 YES 确认: ").strip()
        if confirm != "YES":
            print("已取消。")
            return
        self.db.clear_all_data()
        self.config.reset_to_defaults()
        print("系统数据已清空，配置已恢复默认。")
