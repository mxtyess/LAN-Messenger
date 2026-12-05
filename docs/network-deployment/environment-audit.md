# 网络与域名审计

日期：2026-11-09。先完成只读检查，再按用户确认调整应用域名白名单。

| 项目 | 实际结果 |
| --- | --- |
| 操作系统 | Windows 11 专业版，10.0.26300，64位 |
| 执行身份 | MAXUTAONBPLUS\15205，未提升管理员权限 |
| 工程/私有数据 | D:\LAN-Messenger / D:\LAN-Messenger-Data |
| 应用 | Django 5.2.19 + Waitress，0.0.0.0:8000 |
| 校园以太网 | 10.72.46.193/16，网关10.72.0.1；仍由原网络配置管理 |
| 其他适配器 | Radmin VPN，26.53.132.131/8；未改动 |
| DNS | 以太网配置8.8.8.8、1.1.1.1；未改动 |
| 代理 | Clash Verge、Clash服务、Proxifier正在运行；WinINET系统代理开关关闭，WinHTTP为Direct；存在这些软件不等于已证明某个DNS结果由它们造成 |
| SMB | share共享指向D:\share，445由系统监听；共享/NTFS权限已读取，未修改 |
| Tailscale | 未发现安装程序、CLI或服务；没有安装 |
| 旧穿透 | Cloudflared服务Stopped/Manual；未启动、删除或修改 |
| MXT自启动 | 现有MXT-NB-Autostart，当前账号登录后20秒启动；不是未登录开机模式 |
| 防火墙 | 三个配置文件均启用；读取ActiveStore端口/地址过滤器部分被拒绝，无法完成完整有效规则审计；未增删或禁用规则 |

本机解析mxtweb.cc.cd的NS返回addyson.ns.cloudflare.com、sevki.ns.cloudflare.com，指向Cloudflare。A查询返回不同的127.110.0.x地址；直接指定1.1.1.1/8.8.8.8查询也得到127段结果。Google和Cloudflare的HTTPS DNS查询均失败，无法独立验证Cloudflare控制台中的真实A记录。不得据此断言原域名记录配置错误，也没有修改hosts、代理或系统DNS来绕过。

用户已确认：不在机房安装客户端；本次只做网页网盘、不新增445规则；暂停Tailscale方案，采用自有域名；选定nas.mxtweb.cc.cd并保留mxtweb.cc.cd原记录。

本机Django原白名单127.0.0.1、localhost、10.72.46.193、maxutaonbplus保留，追加nas.mxtweb.cc.cd；AUTO_ALLOWED_HOSTS=True保留。配置和settings.py副本位于私有backups，不放在共享目录。
