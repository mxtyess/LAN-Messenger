# 架构与开源选型

2026-11-04 核对：Django 5.2.19 为 2026-11-03 发布的 LTS 安全修复版本；支持 Python 3.10–3.14。本机原 Python 3.9 不兼容，因此工程使用 uv 提供的独立 CPython 3.13 和 `.venv`，不替换系统 Python。

| 方案 | 许可证 / 维护证据 | 适配与成本 | 结论 |
| --- | --- | --- | --- |
| [LocalSend](https://github.com/localsend/localsend) | Apache-2.0；仓库存在持续版本及开发活动 | Flutter/Dart 客户端，设备发现与点对点传输；改为 Django 单一持久收件箱需替换核心架构 | 与固定栈和浏览器历史归档存在架构冲突 |
| [Zulip](https://github.com/zulip/zulip) | Apache-2.0，部分历史组件 MIT 等，见原 LICENSE；仓库有持续开发和安全流程 | 完整团队聊天服务，官方部署体系远超 Windows + SQLite + 单进程需求；削减依赖成本高 | 与固定部署架构冲突 |
| [Django](https://github.com/django/django) + [HTMX](https://github.com/bigskysoftware/htmx) + [Waitress](https://github.com/Pylons/waitress) | Django BSD-3-Clause；HTMX Zero-Clause BSD；Waitress ZPL-2.1；官方维护文档和发行版可核验 | 直接复用认证、会话、CSRF、ORM、模板、流式上传和 WSGI，无 Redis/数据库服务/Node 常驻进程 | 采用，只编写本项目业务层 |

依赖：Django 5.2.19、Waitress 3.0.2、python-dotenv 1.2.1、Pillow 12.1.1。Django 传递依赖由安装器解析；完整实装版本见 `requirements.lock.txt`。HTMX 2.0.8 本地 vendoring，许可证位于 `static/vendor/HTMX-LICENSE.txt`，运行时不访问 CDN。Pillow 只负责受控图片缩略图，避免原始 SVG/HTML 在同源环境内执行。

## 数据流

浏览器登录 → Django 会话/CSRF → 管理员私人收件箱 / 普通用户只读云盘 → 同一个SQLite私有数据库。

浏览器逐文件上传 → Waitress 超过 512 KiB 溢写私有临时目录 → Django 磁盘上传处理器（64 KiB 分块，计数限额）→ 专用共享日期目录 UUID 文件 → 短事务写入消息/附件元数据。文件 IO 不占用 SQLite 写事务。客户端每个请求带 UUID，重试去重；文件大小和 SHA-256 随写入计算。一次 API 请求的附件总量受同一个 500 MB 限制，UI 多选按文件顺序发送，因此可发送多个 500 MB 文件。

下载只接受消息与附件数字 ID，验证关联、消息未删除、登录状态及规范化相对路径。原始文件总是 attachment + application/octet-stream + nosniff。缩略图只提供重新编码的 JPEG。文件目录、数据库、日志、备份和 .env 没有公开静态路由。

SQLite 使用 30 秒锁等待和短写事务，适合个人少量设备；不支持多人聊天室、在线状态、WebSocket、全文搜索引擎或断点续传。最多 4 个 Waitress 工作线程和 32 个连接。每页 50 条；默认轮询 3 秒，后台 30 秒。ETag 避免无变化时替换 DOM。非最新历史页保留当前页，可点击“最新一页”。

`can_manage` 统一要求已认证、active、superuser；`admin_required` 保护聊天查询/归档/发送/删除/附件下载预览和云盘发布/撤下。上传中间件在解析multipart前拒绝普通用户。普通用户根路由跳转云盘，只有云盘独立数字ID接口可下载已发布条目，不能使用聊天附件地址。不是每用户隔离的多人聊天系统。设备名只用于展示，不是认证凭据。SMB 访问完全由原 Windows 共享权限决定，Django 登录不能收回已经拥有的 SMB 权限。

云盘新增 `CloudFile`，使用带唯一约束和PROTECT的附件引用，记录发布人、发布时间，不复制物理文件或消息正文。重复转发get_or_create保持幂等。聊天软删除仅使聊天下载失效，云盘独立授权不依赖聊天deleted_at；撤下云盘条目立即使云盘地址404。清理命令跳过任何仍有云盘引用的消息。发布和清理的状态检查在短事务内先获取SQLite写锁，避免过期读取导致误删引用文件。云盘列表select_related、每页50条、10秒前台/30秒后台轮询；只读账号不请求聊天及日期归档。

文件物理清理由显式命令处理。普通网络/写入失败清理临时和未提交文件；强制断电/杀进程有可能留下未关联的UUID文件，见README维护说明。所有删除命令仅从数据库中取UUID相对路径，绝不扫描删除共享根目录内容。

参考：[Django 发布说明](https://docs.djangoproject.com/en/5.2/releases/5.2.19/)、[上传处理](https://docs.djangoproject.com/en/5.2/topics/http/file-uploads/)、[Waitress 缓冲设置](https://docs.pylonsproject.org/projects/waitress/en/latest/arguments.html)。
