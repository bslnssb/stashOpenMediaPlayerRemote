import json
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote

# log.py 随插件包一起分发。Stash 卸载/更新插件时会先删掉 log.py 再装回，
# 中途失败就留下「有 .js/.py 但没有 log.py」的半残目录；此时 import 失败
# 会让整个后端在启动瞬间崩掉（ModuleNotFoundError: No module named 'log'），
# 按钮点了完全没反应。日志缺失不应该让插件功能失效，所以这里兜底。
try:
    import log
except Exception:  # pragma: no cover - 只在插件目录不完整时触发
    class _FallbackLog:
        """最小可用日志器：沿用 Stash 约定的 SOH + 级别字符 + STX 前缀写 stderr。"""

        @staticmethod
        def _emit(level_char, message):
            try:
                for line in str(message).split("\n"):
                    print(
                        "\x01{}\x02 {}".format(level_char, line),
                        file=sys.stderr,
                        flush=True,
                    )
            except Exception:
                pass

        def trace(self, m):
            self._emit("t", m)

        def debug(self, m):
            self._emit("d", m)

        def info(self, m):
            self._emit("i", m)

        def warning(self, m):
            self._emit("w", m)

        def error(self, m):
            self._emit("e", m)

    log = _FallbackLog()
    log.warning(
        "log.py is missing (incomplete plugin install); using the built-in fallback logger"
    )


def read_plugin_input():
    """读取并容错解析 Stash 传给插件的 JSON。

    真正根因（2026-11-10 复核）：Stash 写出的是**完全合法的 UTF-8 JSON**。
    但在中文 Windows 上 ``sys.stdin.read()`` 会按系统 ANSI 代码页
    （gbk / cp936）解码：UTF-8 的中文字节被解成乱码，且某个中文字符的
    末字节会被 gbk 当成双字节字符的前导字节，把紧随其后的一个反斜杠
    一起"吃掉"，于是 JSON 里原本成对的反斜杠只剩一个，
    ``server_connection.Dir`` 变成含非法转义序列的字符串，
    json.loads 抛 ``JSONDecodeError: Invalid \\escape``，进程 exit 1，
    播放器永远不会被启动。

    正确做法：避开文本层，用 ``sys.stdin.buffer.read()`` 直接读**原始字节**，
    再按 UTF-8 解码。
    保留正则兜底只是为了兼容确实存在非法转义的旧版 / 手工输入。
    """
    # pythonw / 被包装过的解释器下 sys.stdin 可能是 None，
    # 直接访问 .buffer 会 AttributeError（看不出是配置问题还是输入问题）。
    stream = getattr(sys.stdin, "buffer", None)
    raw_bytes = stream.read() if stream is not None else b""
    if not raw_bytes.strip():
        log.error("No plugin input received on stdin (empty payload)")
        sys.exit(1)

    raw = raw_bytes.decode("utf-8", errors="replace")

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # 只把「后面不是合法 JSON 转义字符」的单个反斜杠补成 \\；
        # 合法成对转义（\\、\"、\uXXXX 等）原样保留，不会被破坏。
        fixed = re.sub(
            r'\\(?:\\|["/bfnrtu])|\\',
            lambda m: m.group(0) if len(m.group(0)) == 2 else r"\\",
            raw,
        )
        try:
            return json.loads(fixed)
        except Exception:
            # 留一份现场，方便以后排查别的序列化问题。
            # 用系统临时目录，不再写死 C:\temp（Docker/Linux 上那个路径不存在）。
            dump = os.path.join(
                tempfile.gettempdir(), "stash_plugin_input_error.txt"
            )
            try:
                with open(dump, "w", encoding="utf-8", errors="replace") as f:
                    f.write(raw)
                log.error("Unparsable plugin input dumped to: {}".format(dump))
            except OSError:
                pass
            raise


def resolve_path(value):
    """按需还原百分号编码，而不是无脑 unquote。

    网页端传的是 ``encodeURIComponent(path)``，后端要解码；但同一个任务也可能
    被别的客户端/旧版前端用**原始路径**直接调用。原始路径本身就是合法文件名，
    无条件 unquote 会把文件名里的 ``%41``、``%20`` 这类字面量改坏
    （例如 ``120%41.mp4`` 变成 ``120A.mp4``，于是打不开）。

    规则：谁在磁盘上真实存在就用谁；都不存在时退回「解码后」以兼容旧前端。
    """
    if not value:
        return value
    decoded = unquote(value)
    if decoded == value:
        return value
    if os.path.exists(value):
        return value
    if os.path.exists(decoded):
        return decoded
    return decoded


json_input = read_plugin_input()
args = json_input.get("args", {}) or {}
name = args.get("name", "mediaplayer")

# 只记录 args：原实现把整个 server_connection（含 session cookie / ApiKey）
# 打进 Stash 日志，属于不必要的凭证外溢。
log.info(json.dumps({"args": args}, indent=2, ensure_ascii=False))

if name == "mediaplayer":
    mediaplayer_path = args.get("mediaPlayerPath", "") or ""
    path = args.get("path", "") or ""

    # 前端经 encodeURIComponent 编码传递，这里按需还原（见 resolve_path）
    mediaplayer_path = resolve_path(mediaplayer_path)
    path = resolve_path(path)

    log.debug("mediaplayer_path: {}".format(mediaplayer_path))
    log.debug("{}: {}".format(name, path))

    if not mediaplayer_path or not path:
        log.error(
            "Missing player or media path: player={!r} path={!r}".format(
                mediaplayer_path, path
            )
        )
        sys.exit(1)

    # 播放器不存在是配置错误，直接失败退出：
    # 原实现只 warning 然后继续 Popen，异常被吞、进程仍 exit 0，
    # Stash 侧看起来「任务成功」，用户只看到「点了没反应」。
    if not os.path.exists(mediaplayer_path):
        log.error(
            "Media player not found at: {}. Fix the Media Player Path setting "
            "(for Docker/remote setups enable Use Remote Protocol Handler instead).".format(
                mediaplayer_path
            )
        )
        sys.exit(1)

    # 文件不存在不阻断：路径映射到别的机器/挂载点很常见，交给播放器报错
    if not os.path.exists(path):
        log.warning("Media file not found on this machine: {}".format(path))

    try:
        log.debug("Attempting to launch: {} {}".format(mediaplayer_path, path))
        subprocess.Popen([mediaplayer_path, path])
        log.info("Media player launched successfully")
    except FileNotFoundError as e:
        log.error("Media player executable not found: {}".format(e))
        sys.exit(1)
    except OSError as e:
        log.error("Failed to launch media player: {}".format(e))
        sys.exit(1)
    except Exception as e:
        log.error("Unexpected error launching media player: {}".format(e))
        sys.exit(1)