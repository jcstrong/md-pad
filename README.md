# MD 速贴

粘贴即读的 Markdown 速贴：把一大段 Markdown 粘进来，保存后随时随地打开就是排版好的文章。支持多文档列表、亮暗模式、跨设备同步，并提供给 Agent 用的写入 API。

## 功能

- **GitHub 风格排版**：使用 github-markdown-css，亮 / 暗两套主题，跟随系统或手动切换
- **GFM 全支持**：表格、任务列表、代码块语法高亮（highlight.js）、删除线、引用，另加 `==高亮==` 语法
- **多文档**：列表页里每篇文档是一张卡片，显示标题和带格式的前几行预览
- **编辑器**：草稿自动保存、字数与阅读时长统计、拖入或打开 `.md` 文件、导出、复制源码
- **阅读体验**：自动目录、标题锚点、阅读进度条、按文档记忆阅读位置
- **跨设备同步**：内容存在服务端，配合 Tailscale 在手机、平板、电脑上读写同一份
- **Agent API**：一行 `curl` 就能把文字写进列表，并返回直达链接

## 快速开始

需要 Python 3.7+，只依赖标准库。

```bash
git clone https://github.com/jcstrong/md-pad.git
cd md-pad
python3 assemble.py      # 构建页面：src/ → index.html
python3 server.py        # 启动服务，监听 127.0.0.1:8321
```

浏览器打开 <http://127.0.0.1:8321/>。

也可以完全不启服务：构建后直接用浏览器打开单文件页面，此时文档保存在浏览器本地（localStorage），不会跨设备。

## 通过 Tailscale 跨设备访问

服务只监听本机回环地址，用 `tailscale serve` 发布到你的 tailnet（自动 HTTPS，只有你的设备可达）：

```bash
tailscale serve --bg --https=8901 localhost:8321
```

之后在任意已登录 Tailscale 的设备上打开 `https://<机器名>.<你的 tailnet>.ts.net:8901/`。

想开机自启、崩溃后自动拉起，macOS 下可以加一个 launchd 任务。把下面的内容存为 `~/Library/LaunchAgents/local.md-pad.plist`（路径换成你的 clone 位置）：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>local.md-pad</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>/path/to/md-pad/server.py</string>
    </array>
    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>
</dict>
</plist>
```

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.md-pad.plist
```

## Agent API

接口无鉴权，安全性取决于网络可达范围（只有 tailnet 内的设备能访问）。

| 方法    | 路径              | 说明                                 |
| ------- | ----------------- | ------------------------------------ |
| `GET`   | `/api/docs`       | 文档列表（含预览，按更新时间倒序）   |
| `POST`  | `/api/docs`       | 新建文档，返回直达链接               |
| `GET`   | `/api/docs/{id}`  | 单篇全文                             |
| `PUT`   | `/api/docs/{id}`  | 更新文档                             |
| `DELETE`| `/api/docs/{id}`  | 删除文档                             |

新建文档：

```bash
curl -X POST https://<host>/api/docs \
  -H 'Content-Type: application/json' \
  -d '{"content":"# 标题\n\n正文","title":"可选，默认取首个标题"}'

# 也可以直接发送纯文本或整个文件
curl -X POST https://<host>/api/docs \
  -H 'Content-Type: text/plain' --data-binary @note.md
```

返回：

```json
{"ok": true, "doc": {"id": "…", "title": "…"}, "url": "https://<host>/#/d/<id>"}
```

## 目录结构

```
├── server.py           # HTTP 服务 + 文档 API（仅标准库）
├── assemble.py         # 构建脚本：把模板、库、图标内联成单文件 index.html
├── src/
│   ├── template.html   # 页面模板，样式与逻辑都在这里
│   ├── vendor/         # marked、highlight.js、github-markdown-css
│   └── icons/          # lucide 图标
├── index.html          # 构建产物（未入库）
└── data/               # 运行时的文档数据（未入库）
```

改完 `src/template.html` 后运行 `python3 assemble.py`，服务每次请求都会重新读取页面，无需重启。

## 第三方库

| 库                                                                       | 许可证 |
| ------------------------------------------------------------------------- | ------ |
| [marked](https://github.com/markedjs/marked)                               | MIT    |
| [highlight.js](https://github.com/highlightjs/highlight.js)               | MIT    |
| [github-markdown-css](https://github.com/sindresorhus/github-markdown-css) | MIT    |
| [Lucide](https://lucide.dev)                                               | ISC    |
