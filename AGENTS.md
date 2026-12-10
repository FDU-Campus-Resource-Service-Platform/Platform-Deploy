# Platform-Deploy

- 本仓库维护部署、Nacos/APISIX 模板、三套环境和运维文档。Java 业务代码在 PlatformCloud，前端在 PlatformView。
- `.env`、个人配置、私钥、运行数据、真实凭证不进入 Git；Nacos 应用 YAML 保存实际应用连接配置。
- DEV / TEST / PROD 分别使用独立 Nacos、MySQL、Redis、MongoDB、APISIX，不共享业务数据或注册记录。
- 应用发布只更新选定应用，不执行中间件重建或数据卷删除。发布前拉取固定 digest，保存上一版记录。
- 新版本 Flyway 变更应向后兼容；应用镜像回退不意味着数据库自动回退。
- `dev.properties` 的个人实例隔离只用于 DEV；测试、生产运行无 developer 标签的服务器实例。
- 文档、脚本注释使用中文；读取文件显式 UTF-8。验证 Compose、脚本测试和 DEV 实际发布后再声称成功。
