# 回滚

本轮唯一生产配置变化是私有.env中的ALLOWED_HOSTS新增nas.mxtweb.cc.cd。原有域名/IP保留，没有改动数据库、上传路径、网络适配器、DNS、路由、代理、SMB或防火墙。

恢复时可从 `D:\LAN-Messenger-Data\backups\env-before-nas-domain-*.env` 选定本次备份，核对后只恢复ALLOWED_HOSTS原值，再运行stop-server.bat和start-server.bat。不要批量覆盖之后新增的配置；settings-before-nas-domain-*.py只是未修改settings.py的备份。

Cloudflare尚未修改，无需外部回滚。未来新增nas记录前先备份其既有记录；只处理本次创建的精确名称/记录ID，不删除整个区域或根域名的旧穿透记录。
