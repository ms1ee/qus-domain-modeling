"""Console input helpers with validation."""

YES_WORDS = ("y", "yes", "是")


def read_text(prompt_text):
    return input(prompt_text).strip()


def choose_option(prompt_text, options,
                  error_text="输入无效，请输入菜单中列出的编号。"):
    """Keep asking until the input matches one of the allowed options (case-insensitive)."""
    allowed = {str(o).lower() for o in options}
    while True:
        value = input(prompt_text).strip().lower()
        if value in allowed:
            return value
        print(error_text)


def confirm(prompt_text):
    return input(f"{prompt_text} (y/n): ").strip().lower() in YES_WORDS
