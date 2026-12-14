# Changelog

## 1.0.4 — 2026-12-14

Bug-fix release from a follow-up audit of 1.0.3. No new settings; drop-in
replacement for the eight files in `src/`.

### Fixed

1. **A partial plugin install no longer disables the button.**
   `import log` at module scope was fatal: when Stash's update/uninstall step
   deletes `log.py` and fails before copying it back, the folder keeps the
   `.js`/`.py` but loses the logger, and every click died with
   `ModuleNotFoundError: No module named 'log'` before the player was ever
   started. A missing logger now falls back to a built-in stderr logger and
   playback keeps working. (Seen three times on the maintainer's machine.)

2. **Percent-encoding is only undone when it is really needed.**
   The backend used to call `unquote()` unconditionally. A raw path containing
   a literal `%41` / `%20` (perfectly legal Windows file name) was rewritten to
   `A` / a space, so the player was handed a file that does not exist. The path
   that exists on disk now wins; the decoded form is only a fallback for the
   encoded web UI.

3. **`file://` URLs are encoded per segment.**
   `encodeURI()` leaves `#`, `?` and `%` untouched, so a file named
   `clip #2.mp4` produced `file:///…/clip #2.mp4` where everything from `#` on
   is a URL fragment. VLC/MPV users got a non-existent path. Paths are now
   encoded segment by segment (the drive colon stays literal).

4. **Native paths are no longer percent-decoded in the frontend.**
   GraphQL returns a real file path, not a URL; `decodeURIComponent()` on it
   turned `120%41.mp4` into `120A.mp4`. Decoding now happens only on the
   pathname produced by URL parsing, which also keeps `%23` inside a URL from
   being treated as a fragment.

5. **Launch failures are reported instead of silently "succeeding".**
   A missing binary used to log a warning, swallow the `Popen` exception and
   exit 0, so Stash showed a successful task while nothing opened. The plugin
   now exits non-zero with an actionable message.

6. **Smaller hardening.** Empty stdin produces a clear error instead of a
   traceback; the unparsable-input dump moved from the hard-coded `C:\temp` to
   the system temp directory (works in Docker/Linux); `sys.stdin` being `None`
   under `pythonw` no longer raises `AttributeError`.

### Compatibility

- Settings, task name and the `args_map` contract are unchanged; an older
  frontend bundle keeps working because the backend still accepts
  percent-encoded paths.
- Remember to hard-refresh the Stash UI (<kbd>Ctrl</kbd>+<kbd>F5</kbd>) after
  updating, the JavaScript is served from disk.

---

## 1.0.4 — 2026-12-14（中文）

对 1.0.3 的补充审计修复，没有新增设置项，`src/` 八个文件可直接覆盖升级。

1. **插件目录不完整不再导致按钮失效。** 模块顶部的 `import log` 是致命的：
   Stash 更新/卸载会先删掉 `log.py` 再拷回，中途失败就留下「有 `.js`/`.py`、
   没有 `log.py`」的目录，每次点击都在启动播放器之前崩掉
   （`ModuleNotFoundError: No module named 'log'`）。现在缺失日志模块会退回内置
   stderr 日志器，播放照常工作。（维护者本机已遇到三次。）
2. **只在确实需要时才还原百分号编码。** 后端原来无条件 `unquote()`，原始路径里
   字面的 `%41` / `%20`（Windows 合法文件名）会被改成 `A` / 空格，于是播放器
   拿到不存在的文件。现在以磁盘上真实存在的那个形式为准，解码只作为旧前端的兜底。
3. **`file://` URL 改为逐段编码。** `encodeURI()` 不转义 `#`、`?`、`%`，文件名
   `clip #2.mp4` 会生成 `file:///…/clip #2.mp4`，`#` 之后被当 URL 片段丢弃，
   VLC/MPV 用户打开的是不存在的路径。现在逐段 `encodeURIComponent`，盘符冒号保留。
4. **前端不再对原生路径做百分号解码。** GraphQL 返回的是真实路径而不是 URL，
   盲目 `decodeURIComponent()` 会把 `120%41.mp4` 变成 `120A.mp4`。现在只解码
   URL 解析出来的 pathname，顺带修掉 URL 里 `%23` 被当片段起点的问题。
5. **启动失败不再「假装成功」。** 播放器路径不存在时原来只 warning、吞掉
   `Popen` 异常并 exit 0，Stash 侧显示任务成功、用户只看到没反应。现在以非零
   退出并给出可执行的提示。
6. **其他加固。** 空 stdin 给出明确错误而不是 traceback；无法解析的输入转储
   从写死的 `C:\temp` 改到系统临时目录（Docker/Linux 可用）；`pythonw` 下
   `sys.stdin` 为 `None` 时不再抛 `AttributeError`。

兼容性：设置项、任务名与 `args_map` 契约不变；旧版前端 bundle 仍可用（后端依旧
接受百分号编码的路径）。更新后记得 <kbd>Ctrl</kbd>+<kbd>F5</kbd> 强刷，JavaScript
是实时读盘下发的。