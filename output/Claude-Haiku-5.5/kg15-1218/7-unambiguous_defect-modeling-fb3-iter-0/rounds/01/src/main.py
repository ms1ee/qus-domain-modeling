"""Entry point for the Command Line Board Game Battle and Data Statistics System."""

from lobby import GameLobby


def main():
    try:
        GameLobby().run()
    except (KeyboardInterrupt, EOFError):
        print("\n系统已退出。")


if __name__ == "__main__":
    main()
