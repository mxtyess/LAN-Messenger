# Cloudflare域名接入

## 已完成

本机Django白名单已添加pan.mxtweb.cc.cd，备份后重启；模拟该Host访问登录页HTTP200，旧maxutaonbplus同样200，未知Host仍400。仅测试应用Host校验，不等于公共DNS或机房域名访问已通过。

## Cloudflare记录

登录https://dash.cloudflare.com/，在自己账号中确认存在mxtweb.cc.cd这个区域，然后进入DNS记录。新增前检查pan是否已有A/AAAA/CNAME；如有，不直接覆盖，先核对并导出备份。

| 字段 | 值 |
| --- | --- |
| 类型 | A |
| 名称 | pan |
| IPv4 | 10.72.46.193（本次检测值，填写时需确认仍是当前以太网地址） |
| 代理 | DNS only / 仅DNS / 灰云 |
| TTL | 300秒；若控制台不支持则选可用的低TTL |

不要把10段私有地址配置为橙云HTTP代理；Cloudflare公网边缘无法直接连接校园网私有源站。不改变根域名原用途，不启用旧Tunnel服务。

## 客户端验证

机房电脑用PowerShell执行：

```powershell
Resolve-DnsName pan.mxtweb.cc.cd -Type A
Test-NetConnection pan.mxtweb.cc.cd -Port 8000
```

浏览器明确输入 `http://pan.mxtweb.cc.cd:8000/`，不是https或省略8000。若IP访问可行而域名失败，记录解析结果，再按troubleshooting.md区分DNS缓存、私有IP拦截和代理处理。

## DDNS后续

先验证手工A记录及机房访问，再配置自动更新。Cloudflare提供API，ddns-go可复用现成客户端。若需要令牌，由用户在本机界面自行输入，禁止粘贴到聊天、脚本、命令行参数或日志；权限限制在该DNS区域，更新器仅操作pan这个名称。机密配置只能在私有数据目录并限制本机访问。

2026-11-09已完成本机授权及DDNS部署：采用官方ddns-go v6.17.7，仅更新pan的A记录，读取固定“以太网”网卡，每60秒检查。Cloudflare API实测记录为10.72.46.193、仅DNS、TTL300；用户已确认iPhone域名访问成功。登录后30秒启动的MXT-NB-DDNS任务已手动触发验证，返回0，后台进程成功核对记录。没有实际更改生产DHCP地址，也没有执行整机重启测试。操作、凭据位置及回滚见[ddns-operations.md](ddns-operations.md)。
