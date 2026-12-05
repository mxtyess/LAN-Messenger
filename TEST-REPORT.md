# 测试与交付记录

## Windows自启动（2026-11-09）

按用户授权尝试开机触发/S4U/普通运行权限注册任务，Windows以0x80070005拒绝，当前Codex进程未提升权限。没有绕过UAC或修改安全策略。

已成功注册当前账号15205的登录触发任务 `MXT-NB-Autostart`：登录后延迟20秒，Interactive/Limited，隐藏PowerShell启动器，工作目录为工程目录；等内网地址就绪后启动既有Waitress单实例，启动器退出，无额外PowerShell常驻。网络未就绪最多等待3分钟，启动失败计划任务间隔1分钟重试最多3次。该重试仅覆盖启动器失败，不是服务运行期间的持续监控。

实际停止服务后通过Start-ScheduledTask执行冷启动：任务LastTaskResult=0，运行结束State=Ready（启动器已退出），网盘HTTP登录页就绪，新的Waitress PID 32540监听0.0.0.0:8000。已导出当前任务XML到私有backups。未重启电脑或验证真实登录触发。

`install-autostart.bat` 已提供管理员安装入口，可将同名任务升级为开机后45秒启动、无需交互登录的S4U任务；运行身份保持指定账号、Limited权限，直接运行Python服务并在加载Django白名单前等待内网地址。现有任务会先备份。此开机模式尚未注册成功或实测，需要用户以管理员身份执行安装文件。当前生效的仅是登录后自动启动。

## 自动内网地址启动（2026-11-06）

按用户要求配置SERVER_HOST=0.0.0.0、AUTO_ALLOWED_HOSTS=True。每次启动动态发现本机持有的RFC1918 IPv4地址，加入精确ALLOWED_HOSTS；不使用通配白名单，不自动放行26段VPN地址。正式服务保持Waitress，start-dev.bat通过dev.py使用Django runserver，均打印实际内网URL和localhost地址。

验证：40项测试全部通过（原36项+4项网络发现/过滤测试，1.551秒）。实际通过start-server.bat启动并确认监听0.0.0.0:8000；127.0.0.1及当前内网10.72.231.249的登录页面均HTTP200；恶意域名、非本机内网10.99.99.99及26段VPN Host均HTTP400；重复启动识别既有进程。另在临时8001端口实际运行Django runserver 0.0.0.0:8001，登录页就绪，验证后定向停止该测试进程；最终仅正式服务8000保持监听。

IP本身不会因此固定，其他设备仍需使用当前地址；运行期间DHCP地址变化后需要重启刷新白名单。未修改任何Windows网络、SMB、防火墙或代理配置。私有.env修改前已备份。

## Windows启动修复（2026-11-05）

实际复现：以太网DHCP地址从10.72.74.86变为10.72.176.6，私有配置仍绑定旧地址，Waitress报WinError 10049。已备份私有.env并更新SERVER_HOST/ALLOWED_HOSTS，未修改Windows网络、SMB或代理设置。

启动器现在验证本地监听地址、检查后台进程退出、以登录页HTTP响应确认就绪后再报告成功，并输出实际服务PID和URL。启动BAT保留真实退出码，双击失败时暂停显示错误；自动调用可通过进程环境MXT_NO_PAUSE=1禁用暂停。URL显示改用JSON配置结果，避开Windows PowerShell 5.1原生命令字符串引号兼容问题。

已从工程外目录通过实际BAT验证：启动成功、重复启动识别已有进程、停止后再次启动成功、HTTP登录页就绪、无效监听地址被明确拒绝。最终服务运行于http://10.72.176.6:8000/。本轮只验证服务启动相关路径，未重跑业务测试或浏览器UI测试。

## 云盘与权限升级验收（2026-11-04）

- 修改前已创建私有SQLite在线备份、源码ZIP快照。迁移0002新增CloudFile引用表，并将admin设为超级管理员、user设为普通只读账号（清除user的组和显式权限），未改动密码。
- 当前 `manage.py test messenger --verbosity 1`：**36项全部通过，1.324秒**；包括原23项和新增13项权限/云盘测试。迁移一致性检查无变化，Django check无问题，JS语法检查通过。
- 新增覆盖：普通用户首页跳转云盘；不展示上传/撤下控件；聊天消息、归档、聊天文件/预览接口403；有效CSRF下普通用户所有写接口仍403；未发布文件和聊天正文不出现在云盘；转发不复制文件且重复请求幂等；聊天软删除后云盘仍可下载；清理命令跳过引用文件；PROTECT阻止直接删除引用附件；撤下即时撤销下载/预览；无登录不能访问；管理员发布/撤下需要CSRF；搜索/分页/ETag；staff非superuser仍只读。
- 已用真实admin/user登录Waitress执行HTTP验证：上传测试附件→发布→重复发布→user下载并核对SHA-256→拒绝user写入/聊天访问→管理员删除原聊天→user仍能下载→撤下后user下载404。`drive.css`实际HTTP可访问。所有步骤通过。
- 测试附件与测试消息已定向移除；升级前已有2条消息、1个附件完整保留，没有自动将旧附件发布到云盘，现有文件仍由管理员手动决定发布。私有结果：`logs/cloud-permission-http.json`。
- 服务已经重启，仍监听 `10.72.74.86:8000`。刷新页面加载新CSS/JS（已增加资源版本参数）。新云盘未完成浏览器视觉、点击交互或iPhone真机验收；HTTP与后端测试不等于这些界面检查通过。原有浏览器工具限制见下文。

以下记录是初版交付基线；其“所有已授权账号共用聊天”等权限语义已由本次升级替换，当前权限以README顶部表格为准。

执行日期：2026-11-04，Asia/Shanghai。

环境：Windows NT 10.0.26300，独立 CPython 3.13.16、Django 5.2.19、Waitress 3.0.2。系统原 Python 3.9.8 未替换。实际依赖见 `requirements.lock.txt`。

## 已执行检查

- `manage.py migrate --noinput`：成功，正式数据库位于 `D:\LAN-Messenger-Data\db.sqlite3`。
- `manage.py makemigrations --check --dry-run`：No changes detected。
- `manage.py test messenger --verbosity 2`：23 项全部通过，0.741 秒，Django 内存测试数据库。
- `manage.py check`：0 issues。
- `python -m pip check`：No broken requirements found。
- `node --check static/app.js` 及 Python compileall：通过。
- `manage.py check --deploy`：4 个尚未启用 HTTPS 的提示：security.W004、W008、W012、W016。没有忽略/屏蔽这些提示；当前内网 HTTP 部署未设置 HSTS、SSL redirect 或 Secure Cookie，HTTPS 开启步骤在 README。
- `scripts/start.ps1`、`scripts/stop.ps1` 实际启动、停止、重新启动成功；PID 身份检查兼容 Windows venv launcher 的父子进程。最终服务绑定 `10.72.74.86:8000`，并非 `0.0.0.0` 或 VPN IP。
- `manage.py backup_data`：成功生成在线 SQLite 备份及附件清单。附件内容不包含在该数据库备份里。

## 14 项需求验收

| 项目 | 结果与实际证据 |
| --- | --- |
| 1. 文字发送、保存 | 通过自动测试与真实 HTTP；中英文、多行、代码、URL按纯文本存储 |
| 2. 多设备读取同一记录 | 两个独立登录会话通过；真实 iPhone/教学楼设备的网络连通性待验收 |
| 3. 文件上传、下载 | Django 测试与 Waitress 真实 HTTP 均通过，多文件 API、ZIP/二进制/PNG、受控图片预览 |
| 4. 文件完整性 | 上传时计算 SHA-256，真实 HTTP 流式下载后哈希与字节数一致；重启后再读磁盘复核 |
| 5. 同名不覆盖 | 同名不同内容文件生成不同 UUID；额外模拟 UUID 碰撞时拒绝覆盖，原文件保留 |
| 6. 日期切换 | 测试 UTC 15:59 / 16:01 对应上海跨日；日期过滤、归档及日期存储目录正确 |
| 7. 大文件内存 | 真实上传/下载 524288000 字节，50 ms 间隔采样服务进程工作集，57 个样本；基线 59.27 MiB、峰值 59.32 MiB、增长 0.05 MiB；本机上传+下载约 3.51 秒，不代表 Wi-Fi/远端速度，也不是逐字节严格峰值或并发压力测试 |
| 8. 未登录访问受限 | 消息、归档、下载、预览均重定向登录；上传在解析请求体前拒绝；删除需认证+CSRF |
| 9. 路径穿越 | 拒绝 ../、Windows绝对路径、反斜杠、盘符流语法及被篡改的DB路径；消息与附件ID不匹配404；私有配置/源码路径404 |
| 10. iPhone Safari | 已实现响应式CSS、safe-area、VisualViewport键盘布局、相册/拍照input、Web App manifest；未做真机/移动浏览器交互验证，不标为通过 |
| 11. 重启持久化 | 实际停止并启动新 Waitress 进程，重新登录读取原文字，所有测试附件重新哈希通过 |
| 12. 实际上传位置 | 真实测试的500 MiB及其他附件确实位于 `D:\share\LAN-Messenger-Uploads\2026-11-04\`；验收后仅移除本次测试文件与测试记录 |
| 13. 其他共享文件不受影响 | 开工时记录已有根目录文件大小/SHA-256；真实传输和重启后再次核对，保持一致。未修改共享配置 |
| 14. 数据库保持私有 | 正式DB路径为 `D:\LAN-Messenger-Data\db.sqlite3`；共享根目录无SQLite数据库文件，未新增私有数据目录的普通SMB共享 |

其他覆盖：XSS转义、CSRF、ETag/私有缓存、搜索和分页、上传大小拦截、磁盘上传处理器、模拟读写/数据库错误的回滚清理、软删除阻断下载、SVG不能内联预览、现有共享同级文件保护、UUID请求重试去重。

机器可读的本机 HTTP 测试结果保存在私有 `D:\LAN-Messenger-Data\logs\http-smoke-results.json`。真实测试数据已清理，不给用户留示例聊天和500 MiB测试文件。

## 浏览器验证限制

已尝试打开应用内预览，浏览器清单可看到登录页标题和URL，但页面绑定连续超时，无法取得可靠DOM/截图。随后 Computer Use 因“无法可靠识别 Windows 浏览器当前 URL 以执行策略检查”停止。本轮未继续操作浏览器，也未改用其他浏览器自动化方式绕过该限制。

因此桌面页面视觉、HTMX/原生JS实际交互、拖拽、粘贴截图、复制按钮和深色模式只完成代码与语法检查，尚未完成浏览器交互验收。后端测试和HTTP测试不等于这些界面行为已经通过。未执行断电中断或多文件大并发压力测试。

## 用户侧剩余验收

1. 在宿舍电脑浏览器访问 `http://10.72.74.86:8000/`，使用私有初始账号登录。发送文字，测试 Enter/Shift+Enter、中文输入法、复制、主题、搜索和日期跳转。
2. iPhone与服务器处于可达网络，Safari登录同一地址，观察约3秒同步；弹出键盘并发送消息，检查输入区；尝试相册、拍照、文件上传、图片预览、下载与添加到主屏幕。HTTP一键复制受浏览器限制时使用长按或按README配置HTTPS。
3. 教学楼电脑打开该HTTP地址，登录并读写同一记录。现有SMB可达不能证明TCP8000可达；若网络阻断请先核实IP、服务和学校网络要求。本次未更改防火墙/网络。
4. 手工上传常用 Office/PDF/视频和代码文件，用下载按钮取回，必要时运行 `Get-FileHash -Algorithm SHA256` 比对源文件。

初始管理员通过 Django 命令行创建，随机密码仅在 `D:\LAN-Messenger-Data\initial-admin.json`；首次使用后运行命令行改密，再移除该一次性文件。
