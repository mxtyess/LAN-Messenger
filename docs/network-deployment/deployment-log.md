# 工作日志

## 2026-11-11 自启动后退出与恢复改进

- 今天07:49:17旧登录启动器确实启动过网盘PID20144，任务结果0；08:57检查时该进程已不存在，8000无监听，PID文件遗留。stderr没有退出原因，任务/应用事件查询未提供可用退出记录；不把确切原因归咎于网络、代理或内存。
- 当前以太网10.72.170.4；Cloudflare API确认pan A记录为该地址，仅DNS、TTL300。DDNS进程仍在，日志偶有API连接失败后也有成功核对，未修改其网络路径。
- 先恢复服务，然后备份旧脚本及任务定义，将登录任务改为直接运行项目Python的server.py --scheduled，日志写入私有server.out.log/server.err.log；任务正常时持续Running，没有额外常驻PowerShell。
- 第一次模拟进程异常退出后，虽然RestartOnFailure已设置1分钟/3次，观察窗口内没有自动重试；如实记录该限制，不将其标为通过。
- 增加Windows原生每分钟无限期重复触发，MultipleInstances=IgnoreNew，正常Running时不启动第二实例；原有进程锁仍防止重复服务。取消网络可用性门槛，0.0.0.0监听不依赖先获得DHCP地址；保留登录后20秒触发，运行账号不变。
- stop-server.bat现先禁用并停止本项目任务，人工停服不会被定时拉起；start-server.bat重新启用并通过任务启动服务。已实际验证停服后任务Disabled、端口不监听，再次启动后恢复Running与HTTP200。
- 本次未修改网络、代理、路由、防火墙、SMB或其他Python进程，没有实施整机重启/注销测试。准确的原进程退出原因仍未确定。
- 原生重复触发实测通过：09:02:35强制退出确认归属的服务PID23764；09:03:24下一次计划触发后，09:03:27观察到新PID9040、任务Running、HTTP200。最终pan域名访问HTTP200。没有把未生效的RestartOnFailure单独视为可靠恢复依据。

## 2026-11-10 访问恢复

- 用户反馈再次无法访问。当前以太网IP为10.72.221.93；Cloudflare API确认pan A记录已同步到该地址，仅DNS、TTL300。DDNS登录任务返回0，08:10:58日志确认更新成功。
- DDNS此前多次连接api.cloudflare.com失败，解析目标为127.110.1.4且连接被拒绝；这是当时的连通故障记录，未改动代理、系统DNS或路由，不能据此确定具体代理组件责任。
- 直接故障是Waitress未运行、8000端口无监听。网盘登录任务返回1；日志确认05:35:38因三分钟未发现LAN地址退出。
- 备份并修正scripts/autostart-logon.ps1：监听0.0.0.0时不再因LAN地址尚不可发现而退出，直接启动通配监听。固定域名已在明确的ALLOWED_HOSTS中，网络恢复后可使用；若启动时没有发现IP，直接IP访问仍需后续重启刷新自动白名单。
- 停止本项目服务后实际触发MXT-NB-Autostart，08:13任务结果0；域名和新IP HTTP均为200。未修改SMB、网络、防火墙或其他Python服务。没有重启整机，也没有代替远端iPhone/机房浏览器验收。

## 2026-11-09

- 读取用户Tailscale任务；按只读阶段检查Windows、网卡/IPv4、监听、Django工程/配置、SMB与ACL、代理进程、路由、DNS、现有服务和自启动任务。
- 发现未安装Tailscale、当前身份未提升、Clash/Proxifier正在运行；未改动这些状态。防火墙过滤器读取部分被拒绝，记录审计限制。
- 按用户规则用find-skills流程检索Tailscale技能，查阅官方Tailscale/MagicDNS文档。用户明确不在机房安装，随后选择暂停Tailscale、改查主机名/自有域名。
- 用户提供mxtweb.cc.cd，NS查询指向Cloudflare。原A查询返回127.110.0.x；不同DNS指定查询也返回127段，外部Google/Cloudflare DoH核验均失败。没有把这些结果误当作已确认的权威记录。
- 用户选定新增nas.mxtweb.cc.cd、保留根域名记录；比较ddns-go和Cloudflare DDNS现成方案，没有从零编写更新器，没有安装新常驻软件。
- Cloudflare插件能力检索未找到可用匹配集成，当前未连接用户DNS账号。
- 备份私有.env及settings.py，追加nas.mxtweb.cc.cd精确白名单，manage.py check通过，停止并重启既有Waitress。
- HTTP实测：Host nas.mxtweb.cc.cd:8000登录页200；旧Host maxutaonbplus:8000为200；未列入Host为400。
- 当前生产IPv4为10.72.46.193，监听0.0.0.0:8000；Tailscale、Cloudflared、代理、SMB、防火墙均未改动。

## 验收状态

| 项目 | 状态 |
| --- | --- |
| 原网盘/原入口 | 本机HTTP验证通过 |
| 新域名的Django Host校验 | 通过 |
| Cloudflare pan记录（用户最终选定） | API核实A=10.72.46.193，仅DNS，TTL300 |
| iPhone域名访问 | 用户反馈通过；机房端仍待验证 |
| DDNS自动更新 | 已部署，计划任务及实际API核对通过 |
| DHCP变化和重启后的固定域名访问 | 未测试，不标通过 |
| Tailscale/MagicDNS | 按用户选择暂停，未安装 |
| 防火墙完整审计 | 非管理员权限受限，未完成 |

## 实际域名前缀调整

用户截图确认实际创建pan.mxtweb.cc.cd的A记录，内容10.72.46.193，仅DNS，TTL5分钟。追加pan到私有ALLOWED_HOSTS（保留nas及旧入口），备份.env并重启；manage.py check通过，新Host登录页HTTP200，旧Host200，未知Host400。本机DNS查询仍得到127.110.0.225，尚未确认机房端实际解析/浏览器访问，不将Host模拟测试记为域名端到端通过。DDNS仍未部署。

## DDNS部署完成（后续进展，2026-11-09 20:44）

- 用户随后确认iPhone通过pan域名访问成功，并授权处理动态IP同步。
- 复用官方ddns-go v6.17.7，发布包SHA-256与GitHub元数据一致；仅读取“以太网”网卡，不选择Radmin VPN，不使用公网IP查询。
- 入口优先使用独立安装的PowerShell 7.6.9。修正Windows PowerShell模块路径和专用目录DACL处理，未改变系统安全策略。
- 用户通过本机窗口输入受限Cloudflare API Token。已验证精确区域/唯一pan A记录与DNS Edit权限，备份记录后首次同步成功；令牌仅在私有受限ddns/config.json内，不在进程参数或聊天中。
- Cloudflare API独立复核：pan.mxtweb.cc.cd A=10.72.46.193，proxied=false，TTL300。更新器多轮日志成功核对同一记录。
- 手动停止本项目更新器后，触发MXT-NB-DDNS任务，LastTaskResult=0；新进程成功启动，20:44:14日志再次确认目标记录一致。任务使用独立pwsh，当前用户登录后延迟30秒；不是未登录开机服务。
- 未开放9876管理监听；未修改Clash、Proxifier、防火墙、SMB、网卡IP、路由或旧Tunnel。重启更新器没有停止网盘。
- 未执行生产DHCP切换、注销或整机重启，不把这些场景记为实测通过。域名缓存与60秒检查会带来短暂更新延迟。
- 本机授权窗口旧setup-status.json仍显示waiting，因此不能用该文件判断当前部署；以实际API、计划任务结果和后台日志为准。
