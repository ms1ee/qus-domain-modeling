"""Game lobby: main menu, battle selection, history, analysis center and system configuration."""
import time

from data.analytics import AnalyticsCenter, REPORT_TYPES
from data.database import DatabaseManager
from game.gomoku import GomokuGame
from game.player import PlayerManager
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager, DISPLAY_STYLES

MAIN_MENU = (
    "1. Start New Battle",
    "2. Continue Battle",
    "3. View Historical Data",
    "4. Data Analysis Center",
    "5. Exit System",
)
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_LABELS = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
REPORT_LABELS = {
    "activity": "近7日对局频率排行",
    "winrate": "胜率统计",
    "heatmap": "开局热力图",
    "patterns": "高频走法序列",
}


def _fmt_time(timestamp):
    if timestamp is None:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp))


class Lobby:
    def __init__(self, db_path, config_path=None):
        self.db = DatabaseManager(db_path)
        self.config = ConfigManager(config_path)
        self.players = PlayerManager(self.db)
        self.analytics = AnalyticsCenter(self.db)

    # ---------------- main loop ----------------
    def run(self):
        try:
            self._report_unfinished()
            while True:
                print("\n=============== 棋类对战系统 ===============")
                for item in MAIN_MENU:
                    print(item)
                choice = input("请输入功能编号: ").strip()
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
                else:
                    print("输入无效，请输入 1 至 5 之间的数字。")
        finally:
            self.config.save()
            self.db.close()

    def _report_unfinished(self):
        unfinished = self.db.get_unfinished_games()
        if unfinished:
            print(f"检测到 {len(unfinished)} 场未完成的对局，可通过『Continue Battle』恢复。")

    # ---------------- battles ----------------
    def _play_game(self, game):
        try:
            result = game.play()
        except (KeyboardInterrupt, EOFError):
            print("\n检测到异常中断，正在保存当前对局进度...")
            if not game.finished and game.game_id is not None:
                game.suspend()
            return
        if result == "finished":
            print("对局已结束，结果已写入数据库。")

    def _select_player(self, label, exclude=None):
        while True:
            players = self.players.list_players()
            limit = self.config.get_max_player_profiles()
            shown = players[-limit:]
            print(f"\n=== 选择{label} ===")
            if shown:
                for player in shown:
                    print(f"  [{player.player_id}] {player.name}")
            else:
                print("  （暂无玩家档案）")
            print("输入玩家编号选择，n=新建玩家，c=系统配置，b=返回")
            choice = input("请输入: ").strip().lower()
            if choice == "b":
                return None
            if choice == "c":
                self.system_configuration()
                continue
            if choice == "n":
                name = input("请输入新玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能超过 20 个字符，且不能与已有玩家重复。")
                    continue
                print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
                return player
            if choice.isdigit():
                player = self.players.get_player(choice)
                if player is None:
                    print("未找到该编号的玩家。")
                    continue
                if exclude is not None and player == exclude:
                    print("两名玩家不能相同。")
                    continue
                return player
            print("输入无效，请重新输入。")

    def start_new_battle(self):
        print("请选择对局类型：1. 五子棋  2. 中国象棋  0. 返回")
        choice = input("请输入编号: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2"):
            print("输入无效，请输入 0-2 之间的数字。")
            return
        game_type = "gomoku" if choice == "1" else "xiangqi"
        player1 = self._select_player("玩家一（五子棋黑方 / 象棋红方）")
        if player1 is None:
            return
        player2 = self._select_player("玩家二（五子棋白方 / 象棋黑方）", exclude=player1)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start()
        self._play_game(game)

    def continue_battle(self):
        unfinished = self.db.get_unfinished_games()
        if not unfinished:
            print("没有可继续的未完成对局。")
            return
        print("=== 未完成的对局 ===")
        for index, record in enumerate(unfinished, start=1):
            label = GAME_LABELS.get(record["game_type"], record["game_type"])
            print(f"{index}. [{record['game_id']}] {label}  "
                  f"开始于 {_fmt_time(record['start_time'])}  "
                  f"{self._name(record['player1_id'])} vs {self._name(record['player2_id'])}")
        choice = input("请输入要继续的编号（0 返回）: ").strip()
        if choice == "0" or not choice.isdigit():
            return
        index = int(choice) - 1
        if not 0 <= index < len(unfinished):
            print("编号超出范围。")
            return
        record = unfinished[index]
        player1 = self.players.get_player(record["player1_id"])
        player2 = self.players.get_player(record["player2_id"])
        if player1 is None or player2 is None:
            print("玩家档案缺失，无法恢复该对局。")
            return
        snapshot = self.db.get_latest_snapshot(record["game_id"])
        game = GAME_CLASSES[record["game_type"]](player1, player2, self.db, self.config)
        game.resume(record["game_id"], snapshot)
        self._play_game(game)

    def _name(self, player_id):
        name = self.db.get_player_name(player_id)
        return name if name is not None else str(player_id)

    # ---------------- history ----------------
    def view_history(self):
        games = self.db.get_all_games()
        if not games:
            print("暂无历史对局记录。")
            return
        print(f"{'ID':>4} {'类型':<8} {'玩家一':<10} {'玩家二':<10} {'开始时间':<19} "
              f"{'结束时间':<19} {'步数':>4} {'结果':<12} {'状态':<11} 关键走法")
        for g in games:
            label = GAME_LABELS.get(g["game_type"], g["game_type"])
            if g["winner_id"] is not None:
                result = f"胜: {self._name(g['winner_id'])}"
            elif g["status"] == "finished":
                result = "和棋"
            else:
                result = "-"
            status = "已结束" if g["status"] == "finished" else "未完成"
            print(f"{g['game_id']:>4} {label:<8} {self._name(g['player1_id']):<10} "
                  f"{self._name(g['player2_id']):<10} {_fmt_time(g['start_time']):<19} "
                  f"{_fmt_time(g['end_time']):<19} {g['total_moves']:>4} {result:<12} "
                  f"{status:<11} {g['key_move_sequence'] or '-'}")

    # ---------------- analysis center ----------------
    def analysis_center(self):
        while True:
            print("\n=== 数据分析中心 ===")
            print("1. 近7日对局频率排行")
            print("2. 胜率统计")
            print("3. 开局热力图与高频走法序列")
            print("4. 导出分析结果 (CSV)")
            print("0. 返回主菜单")
            choice = input("请输入编号: ").strip()
            if choice == "1":
                self._show_ranking()
            elif choice == "2":
                self._show_win_rates()
            elif choice == "3":
                self._show_heatmap()
            elif choice == "4":
                self._export_report()
            elif choice == "0":
                return
            else:
                print("输入无效，请输入 0 至 4 之间的数字。")

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近 7 日暂无对局记录。")
            return
        for rank, (name, count) in enumerate(ranking, start=1):
            print(f"{rank:>3}. {name}  对局数: {count}")

    def _show_win_rates(self):
        player_id = input("输入玩家编号查询个人胜率（回车跳过）: ").strip()
        if player_id:
            if self.players.get_player(player_id) is None:
                print("未找到该玩家。")
            else:
                rate = self.analytics.get_win_rate(player_id)
                print(f"{self._name(player_id)} 总胜率: {rate:.2%}")
        period_choice = input("统计周期 1. 周  2. 月 [默认1]: ").strip()
        period = "monthly" if period_choice == "2" else "weekly"
        stats = self.analytics.get_win_rate_statistics(period_type=period)
        if not stats:
            print("暂无已结束的对局数据。")
            return
        print(f"{'游戏':<8} {'周期':<10} {'对手等级':<13} {'胜场':>4} {'总局数':>6} {'胜率':>8}")
        for s in stats:
            label = GAME_LABELS.get(s["gameType"], s["gameType"])
            print(f"{label:<8} {s['period']:<10} {s['opponentLevel']:<13} "
                  f"{s['wins']:>4} {s['totalGames']:>6} {s['winRate']:>8.2%}")

    def _show_heatmap(self):
        heatmap = self.analytics.get_opening_heatmap("gomoku")
        print("=== 五子棋开局热力图（每个落子位置的累计次数）===")
        print(AnalyticsCenter.render_heatmap(heatmap["grid"]))
        patterns = self.analytics.mine_frequent_sequences("gomoku")
        print("\n=== 高频走法序列（前 10 手，支持度 >= 2）===")
        if not patterns:
            print("暂无满足支持度阈值的走法序列。")
        for index, (sequence, support) in enumerate(patterns, start=1):
            print(f"{index:>3}. {sequence}  (支持度: {support})")

    def _export_report(self):
        print("请选择导出类型：")
        types = list(REPORT_TYPES)
        for index, report_type in enumerate(types, start=1):
            print(f"{index}. {REPORT_LABELS[report_type]}")
        choice = input("请输入编号: ").strip()
        if not choice.isdigit() or not 1 <= int(choice) <= len(types):
            print("输入无效。")
            return
        report_type = types[int(choice) - 1]
        path = input(f"导出文件路径 [默认 {report_type}_report.csv]: ").strip()
        path = path or f"{report_type}_report.csv"
        try:
            self.analytics.export_csv(report_type, path)
        except OSError as exc:
            print(f"导出失败：{exc}")
            return
        print(f"分析结果已导出至 {path}")

    # ---------------- system configuration ----------------
    def system_configuration(self):
        while True:
            print("\n=== 系统配置 ===")
            print("1. 创建玩家档案")
            print("2. 删除玩家档案")
            print("3. 切换棋盘显示风格（当前: " + self.config.get_display_style() + "）")
            print("4. 清空所有系统数据")
            print("0. 返回")
            choice = input("请输入编号: ").strip()
            if choice == "1":
                name = input("请输入玩家名称: ").strip()
                player = self.players.create_player(name)
                if player is None:
                    print("创建失败：名称不能为空、不能超过 20 个字符，且不能与已有玩家重复。")
                else:
                    print(f"已创建玩家 {player.name}（编号 {player.player_id}）")
            elif choice == "2":
                for player in self.players.list_players():
                    print(f"  [{player.player_id}] {player.name}")
                pid = input("请输入要删除的玩家编号: ").strip()
                if self.players.delete_player(pid):
                    print("玩家档案已删除。")
                else:
                    print("删除失败：未找到该玩家。")
            elif choice == "3":
                print("可选风格: 1. compact  2. standard  3. expanded")
                style = input("请输入风格编号或名称: ").strip().lower()
                mapping = {"1": "compact", "2": "standard", "3": "expanded"}
                style = mapping.get(style, style)
                if style in DISPLAY_STYLES and self.config.set_display_style(style):
                    print(f"棋盘显示风格已切换为 {style}。")
                else:
                    print("风格无效。")
            elif choice == "4":
                confirm = input("此操作将删除所有对局与玩家数据，输入 YES 确认: ").strip()
                if confirm == "YES":
                    self.db.clear_all_data()
                    self.config.reset_to_defaults()
                    print("系统数据已清空，配置已恢复默认。")
                else:
                    print("已取消。")
            elif choice == "0":
                return
            else:
                print("输入无效。")
