# LAN Messenger

Windows 局域网个人文件中转与剪贴板工具。Django Templates + HTMX + 原生 JavaScript，SQLite，正式服务使用 Waitress。管理员使用私人文件传输助手，将选定附件发布到云盘；普通用户只能查看和下载已发布的云盘文件。

## 权限与云盘

| 功能 | admin（管理员） | 游客 / user |
| --- | --- | --- |
| 文件传输助手、聊天记录、日期搜索 | 可用 | 禁止访问 |
| 私人助手发送、上传、删除 | 可用 | 禁止 |
| 转发附件到云盘、从云盘撤下 | 可用 | 禁止 |
| 浏览、搜索已发布云盘文件 | 可用 | 无需登录 |
| 云盘文件预览与下载 | 无需安全码 | 输入下载安全码后可用 |
| 三个独立房间的查看、发送、上传、下载 | 可直接使用 | 每个房间分别验证安全码 |
| 房间消息删除、房间附件转发云盘 | 可用 | 禁止 |
| 云盘直接上传、重命名、撤下 | 可用 | 禁止 |
| 读取未发布附件、直接访问聊天附件地址 | 可用 | 禁止 |

首页对游客及普通账号默认进入 `/drive/`，无需账号即可查看已发布文件。左下角保留管理员登录入口；登录管理员可进入原私人文件传输助手并管理云盘。左侧新增一号、二号、三号房间，输入对应安全码后可使用独立聊天式传输页面。权限通过后端验证，手工拼接聊天或写接口地址也会拒绝。管理员角色取自 Django `is_active + is_superuser`；仅 `is_staff` 或普通模型权限不能获取管理权限。当前账号及密码均保留。安全码、权限矩阵和维护见[房间与门禁说明](docs/access-and-rooms.md)。

管理员可直接在云盘上传文件，也可在私人助手或房间中将附件“转发到云盘”。游客浏览后输入下载安全码再预览或下载。房间安全码与下载安全码互相独立。多附件消息可逐个发布；原私人记录不会因升级公开。重命名只改变云盘显示及下载文件名，不改聊天原始名称或UUID磁盘路径。

转发只创建一个 `CloudFile` 数据库引用，不复制磁盘文件、不重复保存附件内容，重复点击不会产生副本。文件仍在同一个专用共享上传目录。主要节省磁盘、重复上传和IO开销；SQLite里只增加一条轻量发布记录，不能把它当作显著降低数据库压力的手段。云盘分页50条，前台10秒同步，后台30秒，ETag避免无变化时替换页面；使用关联查询避免逐行查询附件。

删除原聊天消息后，已发布云盘文件仍可下载。`purge_deleted` 自动跳过仍被云盘引用的整条消息；数据库保护关系也会拒绝直接删除被引用附件。管理员从云盘“撤下”后，普通用户的云盘列表、下载和预览权限立即失效，原附件不会删除；已经下载到设备的副本无法收回。撤下后若原消息已被软删除且超过清理期限，之后显式运行清理命令才可删除物理文件。不要绕开管理命令直接手动删除共享中的附件。

这些限制仅适用于 Web 应用。原 SMB 权限完全独立，已经拥有共享文件夹权限的设备仍可能通过 SMB 访问文件，本次没有修改 SMB 权限。

## 现有路径与保护范围

```text
D:\LAN-Messenger\
├── manage.py / config\ / messenger\（models、views、uploads、storage、tests、migrations）
├── templates\ / static\（包含离线 HTMX）
├── scripts\ / tools\
├── .python\ / .venv\
├── requirements.txt / requirements.lock.txt / .env.example
├── init-db.bat / create-admin.bat / start-dev.bat
├── start-server.bat / stop-server.bat / backup.bat
└── README.md / ARCHITECTURE.md / TEST-REPORT.md
D:\LAN-Messenger-Data\
├── .env                   私有密钥和全部运行配置
├── db.sqlite3             唯一正式数据库，所有日期共用
├── backups\ / logs\ / tmp\
└── initial-admin.json     首次部署的一次性管理员口令（改密后手动删除）
D:\share\                 已存在的 SMB 根目录，权限和原文件不变
└── LAN-Messenger-Uploads\
    └── YYYY-MM-DD\
        ├── UUID.ext
        └── UUID.ext.thumb.jpg（可预览图片的缩略图）
```

应用从 `.env` 读取所有运行路径。`.env` 默认定位在 `D:\LAN-Messenger-Data`；如要迁移私有目录，先给启动进程设置 `APP_DATA_DIR`，再把 `.env` 和数据库迁移过去。工程中不保存秘密。上传目录不会成为公开静态目录。

## 已安装环境与第一次使用

本机原 Python 3.9.8 保持不变。工程 `.python` 内安装独立 CPython 3.13.16，`.venv` 使用它运行。不要单独移动/删除 `.python`，它是虚拟环境解释器的基础。

所有命令在 PowerShell 中执行：

```powershell
Set-Location D:\LAN-Messenger
& .\.venv\Scripts\python.exe --version
.\init-db.bat
```

`init-db.bat` 仅在缺失时生成私有 `.env` 和随机 SECRET_KEY，应用迁移，不覆盖现有配置或删除已有数据库。管理员必须通过命令行创建：

```powershell
.\create-admin.bat
# 或
& .\.venv\Scripts\python.exe manage.py createsuperuser
```

新部署若生成初始账号，用户名为 `admin`，随机密码只保存在本机私有目录。**本机已按用户后续指令更改账号密码，旧 initial-admin.json 中的初始密码不再有效。** 新部署可读取后登录，随后在命令行改密并删除一次性口令文件：

```powershell
Get-Content -LiteralPath D:\LAN-Messenger-Data\initial-admin.json
& .\.venv\Scripts\python.exe manage.py changepassword admin
Remove-Item -LiteralPath D:\LAN-Messenger-Data\initial-admin.json
```

如果尚无任何用户，也可执行 `python setup-initial-admin.py` 一次性生成随机口令。该脚本拒绝覆盖用户或既有口令文件。添加管理员使用 `createsuperuser`；创建普通用户使用 Django `create_user`，不要将普通下载用户设为超级用户。

## 配置

编辑 `D:\LAN-Messenger-Data\.env`，更改后重启服务：

```ini
APP_DATA_DIR=D:/LAN-Messenger-Data
FILE_STORAGE_ROOT=D:/share/LAN-Messenger-Uploads
TIME_ZONE=Asia/Shanghai
MAX_UPLOAD_SIZE=524288000
SECRET_KEY=<初始化自动生成，不要粘贴到聊天或共享目录>
ALLOWED_HOSTS=127.0.0.1,localhost
AUTO_ALLOWED_HOSTS=True
SERVER_HOST=0.0.0.0
SERVER_PORT=8000
WAITRESS_THREADS=4
COOKIE_SECURE=False
HTTPS_REDIRECT=False
CSRF_TRUSTED_ORIGINS=
```

自2026-11-06起，`SERVER_HOST=0.0.0.0` 表示监听所有本机IPv4网卡，避免绑定旧DHCP地址。`AUTO_ALLOWED_HOSTS=True` 会在每次服务启动时发现本机实际持有的10/8、172.16/12、192.168/16内网地址，并逐个加入Django精确白名单，保留localhost/127.0.0.1。不会把任意内网地址、26段VPN地址或公网地址自动放行，也不使用 `ALLOWED_HOSTS=*`；手工配置的域名仍可写入ALLOWED_HOSTS，不能带端口。此功能不更改网卡、DHCP、共享或网络权限。

启动窗口会打印当次内网访问URL和本机localhost地址。`0.0.0.0`只是监听配置，不是其他设备在浏览器里填写的访问地址。电脑IP仍会变化：其他设备需使用启动窗口显示的新IP；如果服务运行期间IP发生变化，停止并重新启动一次刷新白名单即可，不需要修改.env。若需要只监听本机，可改回 `SERVER_HOST=127.0.0.1` 并设置 `AUTO_ALLOWED_HOSTS=False`。程序不会修改Clash、Proxifier、防火墙、SMB或路由，不要配置公网端口转发。

启动时检查代码/数据隔离、共享父目录存在、专用目录读写权限；只可创建专用子目录及私有子目录，不会替你创建共享根目录或修改共享权限。

## 启动、停止与访问

正式运行：

```powershell
.\start-server.bat
# 如需要前台日志：
.\start-server.bat -Foreground
# 另一个窗口停止后台或前台正式服务：
.\stop-server.bat
```

后台启动只运行一个服务，带OS文件锁、PID身份检查。启动前验证监听地址可用，后台启动后通过localhost探测登录页，确认可访问才显示成功并打印当前内网URL；重复点击不会再启动一份。DHCP变化后重启即可重新识别地址。停止脚本只结束本项目的Waitress服务，不会 `taskkill /IM python.exe`。不要同时运行开发服务和正式服务。前台也可以按Ctrl+C正常退出。后台停止使用Windows进程终止，进行中的上传会中断；先等上传完成再停止。普通失败自动清理，强制终止时参见维护说明。

开发阶段：

```powershell
.\start-dev.bat
```

使用 Django runserver，按 Ctrl+C 停止。DEBUG 始终 False，因此同样通过公开资产白名单提供 CSS、JS、图标，不会暴露源码和附件。正式服务不依赖 `runserver` 或 Node。

在宿舍电脑、iPhone Safari、教学楼电脑浏览器打开：

```text
http://启动窗口显示的当前内网IP:8000/
```

管理员登录后读取私人记录；房间访客输入对应安全码后读取该房间记录。iPhone 与服务器必须处于可达的网络；教学楼浏览器访问 HTTP 与此前 SMB 通畅并非同一个端口条件。若连接超时：先检查服务和 IP，查看私有错误日志；本项目没有改动防火墙，如网络拦截 TCP 8000，需要你按学校/宿舍网络规定单独处理，不能据 SMB 成功推断 HTTP 已放通。

## 使用方式

- Enter 发送、Shift+Enter 换行，支持中英文、多行、代码与网址（按纯文本显示）。中文输入法候选确认不会触发发送。
- 点击文字或“复制”复制内容。HTTP 下浏览器 Clipboard API 可能不可用，自动尝试传统复制；仍不支持时可长按/选择复制，HTTPS 提升兼容性。
- 附件按钮选择任意类型文件；相册按钮选照片/视频，拍照按钮调用系统相机。PC 支持拖拽与 Ctrl+V 截图。
- 多选文件在浏览器中按顺序逐个请求，进度表示传输进度，100% 后仍可能进行服务端保存/缩略图处理。单文件默认 500 MiB（524288000 字节）；API 单请求附件总量也不能超过该限额。无断点续传，失败后可从队列重试。取消/掉线时服务端可能已经保存，UUID 请求标识防止同一队列项目重试重复入库。
- 每页 50 条，支持文字/文件名跨日期搜索、日期输入和左侧日期归档（最近 365 个有记录的日期；更早用日期框筛选）。日期分隔线按上海时区。最新页每 3 秒同步，后台每 30 秒；历史页保持当前页，可点“最新一页”。
- 图片显示重新编码的 JPEG 缩略图，点击放大并可下载原图；超过安全像素限制、损坏图片及不支持格式只显示文件卡片。HEIC 通常需要下载至 iPhone 查看。文件下载强制 attachment，上传的 HTML/SVG/代码不执行。视频支持下载，不包含转码或在线播放。
- “删除”软删除聊天记录，传输助手内隐藏且聊天下载接口失效；已发布云盘文件保留。云盘引用解除后才可由维护命令清理。已经通过 SMB 访问的人仍受原共享权限控制；Django 登录与 SMB 权限独立。
- 右上角切换浅色/深色；模式和随机设备标识保存在浏览器本地，不缓存聊天正文。
- iPhone Safari → 分享 → 添加到主屏幕。提供 Web App manifest 和 standalone 元标签；不注册 Service Worker，不离线缓存私人记录。部分 iOS 版本自定义图标/安装能力依赖 HTTPS，真机验证见测试报告。

## Windows 自动启动

2026-11-16起，后台任务改用项目的`pythonw.exe`运行，保持原登录触发和每分钟恢复机制，不再创建Python控制台窗口。手动启动仍用start-server.bat，启动检查结束后窗口自动退出，不需要保留终端。停服继续使用stop-server.bat。运行日志仍在私有logs/server.out.log及server.err.log。额外VBS入口的执行测试被自动审批拦截，已撤回该入口，未将其作为可用启动方式交付。

2026-11-11已更新计划任务 `MXT-NB-Autostart`，当前模式为：**账号15205登录Windows后20秒自动启动**。不依赖Codex，不需要手动打开BAT；任务直接运行项目Python的 `server.py --scheduled`，不增加常驻PowerShell。正常服务的任务状态为Running，日志追加写入私有 `logs/server.out.log`、`logs/server.err.log`。Ready不能表示网盘正在运行，需结合进程和HTTP检查。

当前进程无管理员权限，开机未登录模式注册被Windows拒绝。若需要**开机后不登录也启动**，右键工程内 `install-autostart.bat` →“以管理员身份运行”。它将同名任务升级为开机后45秒启动，运行身份仍为指定普通权限账号，使用S4U、不保存账号密码；注册前备份已有任务。开机模式直接运行Python服务，不增加常驻PowerShell，并在加载Django地址白名单前等待内网就绪。管理员安装成功后可在任务计划程序里手动运行验证。

查看、临时禁用和恢复自启动：

```powershell
Get-ScheduledTask -TaskName MXT-NB-Autostart
Get-ScheduledTaskInfo -TaskName MXT-NB-Autostart
Disable-ScheduledTask -TaskName MXT-NB-Autostart
Enable-ScheduledTask -TaskName MXT-NB-Autostart
```

服务的任务同时配置每分钟重复触发和IgnoreNew：任务仍在运行时不启动新进程，进程退出后下一次触发重新运行。这不监控进程卡死或HTTP健康。保留Windows原生[RestartOnFailure](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-restartonfailure-settingstype-element)的1分钟/3次配置，但实测按需启动后强制退出未触发该机制，因此以重复触发兜底。

日常停服用stop-server.bat，它先禁用并停止本项目计划任务，避免定时恢复撤销人工停服；此操作也暂停下次登录自动启动。再次运行start-server.bat会启用并启动受监控任务，恢复自启动。不要用任务管理器结束进程代替维护停服，否则可能被自动拉起。彻底取消自启动可删除同名任务。网络、睡眠和关机会影响访问；本项目没有修改电源、网络、SMB、防火墙或代理设置。

## HTTPS 预留

Waitress 负责 WSGI，不直接终止 TLS。需要时在可信内网反向代理后运行它，并绑定 `127.0.0.1`；证书必须由 iPhone/电脑信任，域名必须在 ALLOWED_HOSTS 内。代理保持正确 Host，使用固定 HTTPS 对外访问时可在 `server.py` 为 Waitress 显式设置 `url_scheme='https'`；或者仅针对指定可信代理地址配置 Waitress 的 trusted_proxy/trusted_proxy_headers。不要无条件信任客户端 X-Forwarded-Proto。

代理就绪后设置 `COOKIE_SECURE=True`、`HTTPS_REDIRECT=True` 和 `CSRF_TRUSTED_ORIGINS=https://实际内网域名`，重启并验证登录、上传与重定向。代理上传上限和超时应覆盖 500 MiB 及慢速连接。交付没有安装代理、证书或修改网络。HTTP 下局域网链路本身不加密。

## 备份、恢复与清理

校园网固定域名入口：`http://pan.mxtweb.cc.cd:8000/`。已部署ddns-go读取以太网IP并自动同步此A记录，域名不随DHCP改变。更新器随当前Windows用户登录启动，操作及限制见[DDNS维护说明](docs/network-deployment/ddns-operations.md)。

```powershell
.\backup.bat
# 或
& .\.venv\Scripts\python.exe manage.py backup_data
```

使用 SQLite online backup API，生成一致的数据库副本与附件 SHA-256 清单到私有 `backups`。此命令不复制 500 MB 附件，**不是完整备份**。

完整备份：等上传结束 → 停服 → 将 `D:\LAN-Messenger-Data`（含 .env）及 `D:\share\LAN-Messenger-Uploads` 复制到安全磁盘 → 再启动。不要把私有目录复制到 SMB 共享中。恢复先停服，保留当前数据库副本，用同批备份恢复私有数据和专用附件目录，再检查权限、`.env`、运行 `init-db.bat` 并启动；不对 `D:\share` 根目录做整体覆盖。备份包含登录数据与密钥，应只让服务器管理员访问。

软删除物理清理默认仅预览，正式删除前先完整备份：

```powershell
& .\.venv\Scripts\python.exe manage.py purge_deleted --days 30
# 明确永久删除超过30天的软删除消息及其 UUID 文件：
& .\.venv\Scripts\python.exe manage.py purge_deleted --days 30 --execute
```

它仅操作数据库中关联的 UUID 路径及派生缩略图，不删除日期目录，不扫描删除其他共享文件。普通上传失败会自动清理临时文件和未入库文件；断电/强杀进程可能留下孤立 UUID 文件，**不要对整个共享根目录运行清理脚本**。先停服并备份，通过数据库 `stored_relative_path` 清单人工核对专用子目录，清理前保留恢复副本。过期私有 Django 临时文件可预览后清理：

```powershell
.\stop-server.bat
& .\.venv\Scripts\python.exe manage.py cleanup_temp
& .\.venv\Scripts\python.exe manage.py cleanup_temp --execute
.\start-server.bat
```

`logs/app.log` 自动轮转（2 MiB × 4），服务 stdout/stderr 在每次后台启动时重新打开；排障先查看 `logs/server.err.log`。定期检查磁盘剩余量、备份、账号和上传目录。共享文件被外部设备删掉后下载返回 404，数据库不会自动扫描修改其他文件。

升级前先备份停服，在测试副本验证受支持的 Django 5.2 补丁；不要把依赖降回系统 Python 3.9。重建环境可安装 Python 3.13 后创建 `.venv`，再执行 `python -m pip install -r requirements.lock.txt`。HTMX 和 Pillow 的许可证/版本见架构文档与 vendor 文件。

## 测试与验收

```powershell
& .\.venv\Scripts\python.exe manage.py test messenger --verbosity 2
& .\.venv\Scripts\python.exe manage.py check
& .\.venv\Scripts\python.exe manage.py check --deploy
node --check static/app.js
```

测试数据库使用 Django 的内存测试数据库；测试附件位于系统临时目录中的专用测试子目录，不污染正式聊天历史。HTTP 测试见 `tools/smoke_http.py`，它使用私有初始凭据登录本机服务，500 MiB 内容边生成边发送、流式下载校验，并记录服务进程内存。不要在远程地址或现有数据上随意运行压力测试。实际执行结果与真机/远端验证限制见 `TEST-REPORT.md`，未执行的检查不会标为通过。
