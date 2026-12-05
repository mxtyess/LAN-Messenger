# 当前选定方案

原Tailscale + MagicDNS方案需要访问端也加入Tailnet。用户不希望在机房安装客户端，因此已暂停该方案，没有安装Tailscale、Funnel、Exit Node或子网路由。

当前方案：机房浏览器 → 解析pan.mxtweb.cc.cd → 当前校园网IPv4:8000 → 既有Waitress/Django登录接口 → 云盘。Cloudflare只承担DNS解析，不代理HTTP流量。前提是客户端可直接访问宿舍当前IP，且DNS和浏览器允许该域名解析到私有地址；域名本身不提供隧道或公网可达性。

已部署DDNS，将指定以太网的校园网IP变化同步到唯一目标A记录。不使用公网出口IP查询接口，不选择Radmin VPN的26段地址。根域名、其他DNS记录、MX、TXT、旧Tunnel记录保留。

实际选型：官方ddns-go v6.17.7（MIT、Windows原生），已核对发布包哈希、私有网卡IP支持及目标域名语法。使用-noweb禁用管理监听，每60秒检查，TTL300。用户在本机授权后，受限API Token仅保存在私有数据目录的受限ddns配置中；MXT-NB-DDNS计划任务在当前Windows用户登录后30秒启动。任务实测成功，Cloudflare精确记录核验成功；正常DHCP变化及整机重启仍待实际事件验证。维护见[ddns-operations.md](ddns-operations.md)。

来源：
- https://tailscale.com/docs/features/magicdns
- https://developers.cloudflare.com/dns/proxy-status/
- https://developers.cloudflare.com/dns/manage-dns-records/how-to/managing-dynamic-ip-addresses/
- https://github.com/jeessy2/ddns-go
