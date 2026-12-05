# 域名访问故障排查

1. 确认浏览器使用http和8000端口。私有源站尚未配置HTTPS，Cloudflare仅DNS不会提供源站TLS。
2. 直接访问当前校园网IP:8000。若IP也失败，先检查Waitress进程、当前地址和网络可达性。
3. 域名400而IP成功：看私有logs/app.log的DisallowedHost；仅添加精确ALLOWED_HOSTS，不使用*。
4. 域名无法解析或解析结果错误：先在Cloudflare账号中核对实际区域和目标记录，确认仅DNS、无冲突AAAA/CNAME；等待TTL。在没有核实前不删除旧记录。
5. 若本机得到127.110.0.x：可能是实际DNS记录，也可能与本机代理/解析链有关。当前外部DoH验证失败，未定位原因；应对照Cloudflare控制台和机房实测，不自动关闭Clash、Proxifier或改DNS。
6. 本机解析正常而机房不同：分别记录两端结果；校园DNS或浏览器可能对公共域名返回私有IP采取限制，不能保证所有网络都允许。
7. 连接到公网Cloudflare代理地址而源站是10段：确认是否误开橙云；此方案采用仅DNS，不使用Tunnel。
8. IP变更后域名仍旧：当前DDNS尚未部署，手工记录不会自动更新。部署后也需考虑刷新间隔及DNS缓存。
