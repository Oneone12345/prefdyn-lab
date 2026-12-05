"""一次性配置：把 key / 端点 / 模型写进 llmexp/local.json，之后不再碰环境变量。

为什么需要它：Windows 上 Bash、PowerShell、CMD 的环境变量语法各不相同
（export / $env: / set），多行续行符也不同（ \\ / 反引号 / ^ ）。
一次语法不对，命令就在 shell 层失败，什么都不输出——很容易被误判成"程序没反应"。

用法：
  cd C:/Users/28231/Desktop/AI/prefdyn-lab
  python -m llmexp.setup

key 用隐藏输入，不回显、不进 shell 历史。文件已加入 .gitignore。
"""
import getpass
import json
import os
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "local.json")

PRESETS = {
    "1": ("https://api.deepseek.com", "deepseek-flash",
          "DeepSeek 官方（platform.deepseek.com 的 key）"),
    "2": ("https://api.deepseek.com", "deepseek-v4-pro",
          "DeepSeek 官方，Pro 档（更贵更强）"),
    "3": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "deepseek-v4.1-flash",
          "阿里云百炼（百炼控制台的 key）"),
}


def main():
    print("配置 LLM 端点。直接回车用括号里的默认值。\n")
    try:
        return _interactive()
    except (EOFError, KeyboardInterrupt):
        print("\n\n已中断，未写入任何配置。重新运行本脚本即可。")
        return 1


def _interactive():
    for k, (b, m, desc) in PRESETS.items():
        print(f"  {k}) {desc}\n     {b}  +  {m}")
    choice = input("\n选一个 [1]: ").strip() or "1"
    base, model, _ = PRESETS.get(choice, PRESETS["1"])

    base = input(f"base_url [{base}]: ").strip() or base
    model = input(f"model    [{model}]: ").strip() or model

    key = getpass.getpass("api_key  (输入不回显): ").strip()
    if not key:
        print("没有输入 key，未写入。")
        return 1
    if key.startswith(("'", '"')) or key.endswith(("'", '"')):
        print("警告：key 里带了引号，已自动去掉。")
        key = key.strip("'\"")

    with open(PATH, "w", encoding="utf-8") as f:
        json.dump({"base_url": base, "model": model, "api_key": key,
                   "thinking": "disabled"}, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {PATH}")
    print(f"  base_url = {base}")
    print(f"  model    = {model}")
    print(f"  api_key  = {key[:6]}…{key[-4:]}（共 {len(key)} 字符）")
    print("\n下一步：python -m llmexp.preflight")
    return 0


if __name__ == "__main__":
    sys.exit(main())
