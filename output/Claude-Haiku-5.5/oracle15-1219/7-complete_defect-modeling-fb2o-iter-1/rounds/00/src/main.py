"""Command line entry point: main menu, battle flow, history, analysis and system configuration."""

import datetime as dt
import os

from data.database import DatabaseManager
from data.analytics import AnalyticsCenter
from game.player import Player, PlayerManager
from game.gomoku import GomokuGame
from game.xiangqi import XiangqiGame
from utils.config import ConfigManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "data", "battle.db")
EXPORT_DIR = os.path.join(PROJECT_ROOT, "exports")
GAME_CLASSES = {"gomoku": GomokuGame, "xiangqi": XiangqiGame}
GAME_NAMES = {"gomoku": "五子棋", "xiangqi": "中国象棋"}
STATUS_NAMES = {"ongoing": "进行中", "suspended": "已暂停", "finished": "已结束", "forfeited": "已认输"}


def fmt_time(ts):
    if not ts:
        return "-"
    return dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


class Application:
    def __init__(self, db, config):
        self.db = db
        self.config = config
        self.players = PlayerManager(db)
        self.analytics = AnalyticsCenter(db)

    # ----- input helpers -----
    @staticmethod
    def _ask_int(prompt, low, high):
        while True:
            text = input(prompt).strip()
            if not text.isdigit():
                print("输入错误：请输入数字。")
                continue
            value = int(text)
            if low <= value <= high:
                return value
            print(f"输入错误：请输入 {low}-{high} 之间的数字。")

    def _load_player(self, player_id):
        player = self.players.get_player(player_id)
        return player if player else Player(player_id, f"(已删除:{player_id})")

    def _player_name(self, player_id):
        if player_id is None:
            return "-"
        return self._load_player(player_id).name

    # ----- startup / shutdown -----
    def _report_unfinished(self):
        state = self.db.get_system_state()
        if state and state.get("unfinished_game_id"):
            game = self.db.get_game(state["unfinished_game_id"])
            if game and game["status"] in ("ongoing", "suspended"):
                print(f"检测到未完成对战 #{game['game_id']}（{GAME_NAMES.get(game['game_type'])}），"
                      "可通过【继续对战】恢复。")

    def exit_system(self):
        unfinished = self.db.get_unfinished_game()
        self.db.set_system_state(dt.datetime.now().timestamp(),
                                 unfinished["game_id"] if unfinished else None)
        print("已退出系统，感谢使用。")

    # ----- main menu -----
    @staticmethod
    def _print_main_menu():
        print("\n====== 棋类对战与数据统计系统 ======")
        print("1. Start New Battle（开始新对战）")
        print("2. Continue Battle（继续对战）")
        print("3. View Historical Data（查看历史数据）")
        print("4. Data Analysis Center（数据分析中心）")
        print("5. Exit System（退出系统）")
        print("提示：输入 c 进入系统配置")

    def run(self):
        self._report_unfinished()
        while True:
            self._print_main_menu()
            text = input("请选择功能 (1-5): ").strip().lower()
            if text == "c":
                self.system_config()
                continue
            if not text.isdigit() or not 1 <= int(text) <= 5:
                print("输入错误：请输入 1-5 之间的数字（或 c 进入系统配置）。")
                continue
            choice = int(text)
            if choice == 1:
                self.start_new_battle()
            elif choice == 2:
                self.continue_battle()
            elif choice == 3:
                self.view_history()
            elif choice == 4:
                self.analysis_center()
            else:
                self.exit_system()
                return

    # ----- player selection -----
    def _create_player_interactive(self):
        name = input("请输入新玩家名称(1-20字符): ")
        player = self.players.create_player(name)
        if player is None:
            print("创建失败：名称为空、超过20个字符或已存在。")
        else:
            print(f"已创建玩家 {player.name}，ID: {player.player_id}")
        return player

    def _select_player(self, title, exclude_id=None):
        while True:
            players = [p for p in self.players.list_players() if p.player_id != exclude_id]
            print(title)
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("  n. 新建玩家    b. 返回")
            text = input("请输入选项: ").strip().lower()
            if text == "b":
                return None
            if text == "n":
                self._create_player_interactive()
                continue
            if text.isdigit() and 1 <= int(text) <= len(players):
                return players[int(text) - 1]
            print("输入错误：请输入列表中的编号、n 或 b。")

    def _ask_game_type(self, allow_all=False):
        print("请选择棋类: 1. 五子棋  2. 中国象棋")
        print("0. 全部" if allow_all else "0. 返回")
        choice = self._ask_int("请输入选项: ", 0, 2)
        return {1: "gomoku", 2: "xiangqi"}.get(choice)

    # ----- battle flow -----
    def _play(self, game):
        status = game.run()
        if status == "finished" and game.winner:
            print(f"对局结束，胜者: {game.winner.name}")
        elif status == "finished":
            print("对局结束，和棋。")

    def start_new_battle(self):
        game_type = self._ask_game_type()
        if not game_type:
            return
        player1 = self._select_player("选择玩家1（五子棋为黑方先手；象棋为红方先手）:")
        if player1 is None:
            return
        player2 = self._select_player("选择玩家2:", exclude_id=player1.player_id)
        if player2 is None:
            return
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        game.start_new()
        self._play(game)

    def continue_battle(self):
        record = self.db.get_unfinished_game()
        if record is None:
            print("没有未完成的对战。")
            return
        game_type = record["game_type"]
        player1 = self._load_player(record["player1_id"])
        player2 = self._load_player(record["player2_id"])
        moves = self.db.get_moves(record["game_id"])
        cache = self.db.get_latest_cache(record["game_id"])
        print(f"正在恢复对战 #{record['game_id']}（{GAME_NAMES.get(game_type)}）...")
        if cache:
            print(f"数据恢复：最近缓存于第{cache['last_cached_move_number']}步，"
                  f"操作日志中有效走法共{len(moves)}步。")
        game = GAME_CLASSES[game_type](player1, player2, self.db, self.config)
        try:
            game.resume(record["game_id"], record["start_time"], moves)
        except ValueError as error:
            print(f"恢复失败: {error}")
            return
        self._play(game)

    # ----- history -----
    def view_history(self):
        games = self.db.list_games()
        if not games:
            print("暂无历史对战记录。")
            return
        print("\nID  类型    红/黑或黑/白  开始时间             步数  胜者      状态    关键走法(前10步)")
        for game in games:
            winner = "-"
            if game["winner_id"]:
                winner = self._player_name(game["winner_id"])
            elif game["status"] == "finished":
                winner = "和棋"
            key_moves = ";".join(game["move_sequence"].split(";")[:10]) if game["move_sequence"] else "-"
            print(f"{game['game_id']:<4}{GAME_NAMES.get(game['game_type'], game['game_type']):<8}"
                  f"{self._player_name(game['player1_id'])}/{self._player_name(game['player2_id'])}  "
                  f"{fmt_time(game['start_time'])}  {game['total_moves']:<5}{winner:<10}"
                  f"{STATUS_NAMES.get(game['status'], game['status']):<8}{key_moves}")
        choice = input("输入对战ID查看详情（回车返回）: ").strip()
        if not choice:
            return
        if not choice.isdigit() or self.db.get_game(int(choice)) is None:
            print("输入错误：未找到该对战ID。")
            return
        self._show_game_detail(self.db.get_game(int(choice)))

    def _show_game_detail(self, game):
        print(f"\n对战 #{game['game_id']} 详情")
        print(f"棋类: {GAME_NAMES.get(game['game_type'])}")
        print(f"玩家: {self._player_name(game['player1_id'])} vs {self._player_name(game['player2_id'])}")
        print(f"开始: {fmt_time(game['start_time'])}  结束: {fmt_time(game['end_time'])}")
        print(f"总步数: {game['total_moves']}  状态: {STATUS_NAMES.get(game['status'], game['status'])}")
        print(f"认输方: {self._player_name(game['forfeit_by'])}  显示风格: {game['display_style']}")
        print(f"完整走法: {game['move_sequence'] or '-'}")
        print("操作日志:")
        for log in self.db.get_operation_logs(game["game_id"]):
            print(f"  [{fmt_time(log['timestamp'])}] {log['operation_type']}: {log['details']}")

    # ----- system configuration -----
    def system_config(self):
        while True:
            print("\n====== 系统配置 ======")
            print("1. 玩家管理")
            print("2. 棋盘显示风格（当前: %s）" % self.config.get_display_style())
            print("3. 清空所有系统数据")
            print("0. 返回主菜单")
            choice = self._ask_int("请选择: ", 0, 3)
            if choice == 0:
                return
            if choice == 1:
                self._player_management()
            elif choice == 2:
                self._display_style_menu()
            else:
                self._clear_all_data()

    def _player_management(self):
        while True:
            players = self.players.list_players()
            print("\n玩家列表:")
            if not players:
                print("  (暂无玩家)")
            for index, player in enumerate(players, 1):
                print(f"  {index}. {player.name} ({player.player_id})")
            print("1. 新建玩家  2. 删除玩家  0. 返回")
            choice = self._ask_int("请选择: ", 0, 2)
            if choice == 0:
                return
            if choice == 1:
                self._create_player_interactive()
            elif players:
                index = self._ask_int("请输入要删除的玩家编号(0取消): ", 0, len(players))
                if index == 0:
                    continue
                target = players[index - 1]
                if input(f"确认删除玩家 {target.name}? (y/n): ").strip().lower() == "y":
                    self.players.delete_player(target.player_id)
                    print("已删除。")
            else:
                print("当前没有可删除的玩家。")

    def _display_style_menu(self):
        print("1. compact（紧凑）  2. standard（标准）  3. expanded（扩展）  0. 返回")
        choice = self._ask_int("请选择: ", 0, 3)
        if choice == 0:
            return
        style = ConfigManager.DISPLAY_STYLES[choice - 1]
        self.config.set_display_style(style)
        self.config.save()
        print(f"棋盘显示风格已切换为 {style}。")

    def _clear_all_data(self):
        if input("此操作将清空所有对战与玩家数据并恢复默认设置，输入 YES 确认: ").strip() != "YES":
            print("已取消。")
            return
        self.db.clear_all()
        self.config.reset()
        self.config.save()
        print("系统数据已清空，已恢复默认状态。")

    # ----- analysis center -----
    def analysis_center(self):
        while True:
            print("\n====== 数据分析中心 ======")
            print("1. 近7日对战频次排名（滑动窗口）")
            print("2. 玩家胜率统计")
            print("3. 高频走法序列挖掘（SPMF风格）")
            print("4. 开局热力图")
            print("5. 导出分析结果为CSV")
            print("0. 返回主菜单")
            choice = self._ask_int("请选择: ", 0, 5)
            if choice == 0:
                return
            if choice == 1:
                self._show_ranking()
            elif choice == 2:
                self._show_win_rate()
            elif choice == 3:
                self._show_patterns()
            elif choice == 4:
                self._show_heatmap()
            else:
                self._export_menu()

    def _show_ranking(self):
        ranking = self.analytics.get_activity_ranking(7)
        if not ranking:
            print("近7日没有对战记录。")
            return
        print("排名  玩家          近7日对战场次")
        for index, (name, count) in enumerate(ranking, 1):
            print(f"{index:<6}{name:<14}{count}")

    def _show_win_rate(self):
        player = self._select_player("请选择要统计的玩家:")
        if player is None:
            return
        game_type = self._ask_game_type(allow_all=True)
        rate = self.analytics.get_win_rate(player.player_id, game_type)
        print(f"总胜率: {rate:.2%}")
        for period in ("weekly", "monthly"):
            print(f"-- {period} --")
            stats = self.analytics.get_win_rate_by_period(player.player_id, period, game_type)
            if not stats:
                print("  (无数据)")
            for s in stats:
                print(f"  {s.gameType} {s.periodStart.isoformat()} 胜{s.winCount}/共{s.totalGames} "
                      f"胜率 {s.winRate:.2%}")
        print("-- 按对手等级 --")
        stats = self.analytics.get_win_rate_by_opponent(player.player_id, game_type)
        if not stats:
            print("  (无数据)")
        level_names = {"novice": "新手", "intermediate": "中级", "advanced": "高级"}
        for s in stats:
            print(f"  {s.gameType} 对手{level_names.get(s.opponentLevel, s.opponentLevel)} "
                  f"胜{s.winCount}/共{s.totalGames} 胜率 {s.winRate:.2%}")

    def _show_patterns(self):
        game_type = self._ask_game_type()
        if not game_type:
            return
        patterns = self.analytics.mine_sequences(game_type)
        if not patterns:
            print("数据不足，未挖掘到高频走法序列。")
            return
        print("编号         支持度  频率    走法序列")
        for p in patterns[:20]:
            print(f"{p.patternId:<12}{p.support:<8}{p.frequency:<8.2%}{p.moveSequence}")

    def _show_heatmap(self):
        game_type = self._ask_game_type()
        if not game_type:
            return
        heatmap = self.analytics.build_opening_heatmap(game_type)
        print(heatmap.asciiContent)

    def _export_menu(self):
        print("1. 近7日对战频次排名  2. 玩家胜率  3. 高频走法序列  0. 返回")
        choice = self._ask_int("请选择: ", 0, 3)
        if choice == 0:
            return
        default_name = {1: "ranking.csv", 2: "win_rate.csv", 3: "patterns.csv"}[choice]
        path = input(f"导出路径(回车默认 exports/{default_name}): ").strip()
        if not path:
            path = os.path.join(EXPORT_DIR, default_name)
        try:
            if choice == 1:
                self.analytics.export_ranking_csv(path, 7)
            elif choice == 2:
                player = self._select_player("请选择要导出胜率的玩家:")
                if player is None:
                    return
                self.analytics.export_win_rate_csv(path, player.player_id, "weekly")
            else:
                game_type = self._ask_game_type()
                if not game_type:
                    return
                self.analytics.export_pattern_csv(path, game_type)
        except OSError as error:
            print(f"导出失败: {error}")
            return
        print(f"已导出到 {path}")


def main():
    config = ConfigManager()
    db = DatabaseManager(DB_PATH)
    try:
        Application(db, config).run()
    except (EOFError, KeyboardInterrupt):
        print("\n程序已退出。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
