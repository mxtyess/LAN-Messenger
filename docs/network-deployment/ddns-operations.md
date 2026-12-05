# pan.mxtweb.cc.cd 自动更新

## 方案

使用官方GitHub发布的ddns-go v6.17.7（MIT），程序位于 `D:\LAN-Messenger\tools\ddns-go\ddns-go.exe`。Windows x86_64 ZIP的SHA-256已与GitHub发布元数据核对：`6cdc846cdf8d5a081cfab5bf3f8872961044be33c52b316e49dd993a1c6e7b3e`。二进制自身哈希保存在非机密deployment.json，启动时核对。

更新器固定读取“以太网”网卡IPv4，目标仅 `pan.mxtweb.cc.cd`，显式区域为mxtweb.cc.cd（使用工具支持的 `pan:mxtweb.cc.cd?proxied=false` 写法避免多级域名识别错误），IPv6更新禁用，TTL300秒，检查间隔60秒。不使用公网IP查询网站，不选择Radmin VPN，不修改根域名或旧穿透记录。

域名本身不变，变的是其A记录。地址变化后可能需要等待最多约一次检查间隔加DNS缓存时间；不承诺零中断。服务器关机、退出Windows账号后应用停止、网络或Cloudflare API不可用时，不会继续正常同步。

## 一次性授权

运行工程内 `configure-ddns.bat`，在本机表单里填写受限Cloudflare API Token，不要把令牌发送到聊天、截图或日志。选择API Token而不是Global API Key：Zone DNS Edit、Zone Read，仅mxtweb.cc.cd区域；客户端IP过滤留空，不能填写10段校园私有IP作为Cloudflare API调用出口限制。

程序会先检查准确区域及唯一pan A记录，拒绝冲突CNAME/AAAA和橙云记录；备份该记录，再通过精确记录ID执行首次PATCH，只改IP/TTL/proxied字段验证DNS Edit权限。随后保存配置、注册当前用户登录后30秒启动的 `MXT-NB-DDNS` 计划任务并启动后台进程。

令牌保存在 `D:\LAN-Messenger-Data\ddns\config.json`，这是ddns-go所需的本机私有配置文件，不是脚本。该专用目录关闭继承，仅当前用户、SYSTEM、Administrators有权限；不在SMB共享内，不通过网页公开。配置备份同样只在该目录。没有把令牌放入进程命令行，日志不输出Authorization请求头。需要访问本机文件的管理员仍能读取该配置，请妥善保管本机账号。

新入口优先使用独立安装的PowerShell 7/pwsh.exe，其次Program Files中的PowerShell7，最后兼容Windows PowerShell5.1。旧版模块路径混用及Set-Acl请求多余审计权限问题已修正；只使用当前主机的安全模块和针对本专用目录的DACL修改，不更改系统安全策略或共享权限。

## 日常操作

- 启动：`start-ddns.bat`；停止：`stop-ddns.bat`，只处理本工程ddns-go，不停止网盘。
- 禁用自启动：`Disable-ScheduledTask -TaskName MXT-NB-DDNS`；恢复：`Enable-ScheduledTask -TaskName MXT-NB-DDNS`。
- 修改/轮换令牌：重新运行configure-ddns.bat，验证成功后替换受限配置并重启更新器。
- 日志：私有ddns目录的ddns.err.log、ddns.out.log；setup-status.json只记录授权窗口状态，可能滞后，不能代替API或后台运行验证。不要公开config.json、配置备份或完整授权材料。
- 更新器使用 `-noweb`，不开放9876管理端口，不需要添加入站防火墙规则。
- 计划任务仅负责登录后启动。后台更新器成功启动后若意外退出，当前方案没有持续进程守护，需要检查并重新启动；不是Windows系统服务。

如要开机未登录也运行，需要管理员注册开机任务，并确保同一账号具备读取私有配置的权限。不要将令牌改存到共享目录或放宽D:\share权限。

## 验证与回滚

先检查首次Cloudflare更新/认证结果，再从更新器日志确认目标与实际IP。用户已反馈iPhone通过pan域名访问成功。不能为了验证动态IP更改生产网卡；可以在下一次正常DHCP变化后比较以太网IP、Cloudflare精确记录和客户端解析。

停止并禁用MXT-NB-DDNS可恢复为手工DNS维护，现有pan A记录保留；不删除区域、根域名或其他记录。记录修改前备份为私有record-before-*.json。若回滚IP，先确认旧IP仍属于本机，避免指向其他校园设备。

来源：
- https://github.com/jeessy2/ddns-go
- https://developers.cloudflare.com/fundamentals/api/get-started/create-token/
- https://developers.cloudflare.com/api/resources/dns/subresources/records/methods/edit/

授权窗口和文件准备完成不代表DDNS已生效；最终实测状态以deployment-log.md为准。
