"""一次性配置：把 key / 端点 / 模型写进 llmexp/local.json，之后不再碰环境变量。

为什么需要它：Windows 上三种 shell 的环境变量语法与续行符各不相同，
一次语法不对，命令就在 shell 层失败，什么都不输出——很容易被误判成"程序没反应"。

**key 的输入方式（按可靠程度排序）：**

  1. 文件（推荐）：用记事本把 key 粘进 `llmexp/key.txt`，然后跑本脚本，自动读取。
     —— 记事本粘贴一定成功，绕开控制台粘贴/隐藏输入的各种毛病。
  2. 命令行可见输入：直接粘贴到提示符，会显示出来，但保证能粘贴成功。
  3. `--hidden`：隐藏输入（getpass）。**在 cmd 里对右键粘贴支持很差**，仅在确认可用时使用。

用法：
  python -m llmexp.setup              # 有 key.txt 就自动用，否则可见输入
  python -m llmexp.setup --hidden     # 隐藏输入
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "local.json")
KEYFILE = os.path.join(HERE, "key.txt")

PRESETS = {
    "1": ("https://api.deepseek.com", "deepseek-flash",
          "DeepSeek 官方（platform.deepseek.com 的 key）"),
    "2": ("https://api.deepseek.com", "deepseek-v4-pro",
          "DeepSeek 官方，Pro 档（更贵更强）"),
    "3": ("https://dashscope.aliyuncs.com/compatible-mode/v1", "deepseek-v4.1-flash",
          "阿里云百炼（百炼控制台的 key）"),
}


def _clean(k):
    return (k or "").strip().strip("'\"").strip()


def _read_keyfile():
    if not os.path.exists(KEYFILE):
        return None
    try:
        with open(KEYFILE, encoding="utf-8-sig", errors="replace") as f:
            k = _clean(f.read())
    except Exception:
        return None
    return k or None


def main():
    hidden = "--hidden" in sys.argv
    print("配置 LLM 端点。直接回车用括号里的默认值。\n")
    try:
        return _interactive(hidden)
    except (EOFError, KeyboardInterrupt):
        print("\n\n已中断，未写入任何配置。重新运行本脚本即可。")
        return 1


def _interactive(hidden):
    for k, (b, m, desc) in PRESETS.items():
        print(f"  {k}) {desc}\n     {b}  +  {m}")

    choice = input("\n选一个 [1]: ").strip() or "1"
    base, model, _ = PRESETS.get(choice, PRESETS["1"])
    base = input(f"base_url [{base}]: ").strip() or base
    model = input(f"model    [{model}]: ").strip() or model

    key = _read_keyfile()
    if key:
        print(f"\n已从 llmexp/key.txt 读到 key（{key[:6]}…{key[-4:]}，共 {len(key)} 字符）")
    elif hidden:
        import getpass
        print("\n输入 key（不显示，粘完直接回车）：")
        key = _clean(getpass.getpass("api_key: "))
    else:
        print("\n把 key 粘到下面（**会显示出来**，这是故意的，为了确保粘贴成功）：")
        print("提示：如果右键粘贴没反应，改用记事本存到 llmexp\\key.txt 再重跑本脚本。")
        key = _clean(input("api_key: "))

    if not key:
        print("\n没有拿到 key，未写入。")
        return 1

    if len(key) < 20:
        print(f"\n警告：key 只有 {len(key)} 字符，看起来不完整。仍会写入，请自行核对。")

    with open(PATH, "w", encoding="utf-8") as f:
        json.dump({"base_url": base, "model": model, "api_key": key,
                   "thinking": "disabled"}, f, ensure_ascii=False, indent=2)

    print(f"\n已写入 {PATH}")
    print(f"  base_url = {base}")
    print(f"  model    = {model}")
    print(f"  api_key  = {key[:6]}…{key[-4:]}（共 {len(key)} 字符）")

    if os.path.exists(KEYFILE):
        try:
            os.remove(KEYFILE)
            print("  已删除 llmexp/key.txt（内容已并入 local.json）")
        except Exception:
            print("  提醒：llmexp/key.txt 还在，建议手动删掉")

    print("\n下一步：run_ctx.bat 会自动接着做预检和冒烟测试。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
