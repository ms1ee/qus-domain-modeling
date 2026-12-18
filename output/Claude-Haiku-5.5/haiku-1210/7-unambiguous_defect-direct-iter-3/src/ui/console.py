"""Input helpers with Chinese error prompts."""


def read_choice(prompt, options, input_func=input, output_func=print):
    """Read an integer menu choice that must be one of `options`."""
    valid = set(options)
    while True:
        text = input_func(prompt).strip()
        if text.isdigit() and int(text) in valid:
            return int(text)
        output_func("输入无效，请输入菜单中列出的数字选项。")


def confirm(prompt, input_func=input):
    return input_func(prompt).strip().lower() in ("y", "yes", "是")
