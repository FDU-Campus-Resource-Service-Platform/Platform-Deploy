# 底座验收记录

日期：2026-12-10；实际部署仅 DEV（113.44.243.40）。

## 已完成

- 后端 common、三个 D 服务及统一 Dockerfile / Jenkinsfile 已提交 `feat/platform-foundation`，PR #2 待合并。团队当前拉该分支；合并后再以 main 为开发起点。
- 本地 JDK 21 Maven 全仓 verify 成功；GitHub 后端 CI 成功。
- 独立 Platform-Deploy 仓库已建立，GitHub 配置 CI 成功。DEV/TEST/PROD 两类 Compose 共六份解析均通过。
- 发布脚本 4 项测试成功，覆盖可变镜像拒绝、拉取失败不替换运行服务、健康失败恢复上一版、PROD 缺少 TEST 验收记录时停止。
- Jenkins 2.580.3 及固定 74 个插件成功启动，JCasC 建立管理员、凭据和两个任务。两个 Jenkinsfile 都通过运行中 Declarative compiler 校验。
- Jenkins `PlatformCloud #4` SUCCESS：完整测试、三个镜像构建、HTTPS registry 推送、digest 发布记录归档。
- Jenkins `Platform-Deploy #1` SUCCESS：通过 SSH 读取并固定部署 Git 版本，拉取同一归档的三个 digest，更新 DEV 应用并通过健康和镜像版本核对。
- 当前后端版本 `1fd84c620336dc60d0979380001de555c55d37af`；镜像清单见 `releases/dev-foundation.json`，当前/上一版及历史在服务器 `.runtime/dev/`。
- 公网登录页 `http://113.44.243.40/jenkins/login` 返回 200；Nacos / APISIX Dashboard 沿用现有地址。
- DEV 登录、当前用户、角色、资源目录、通知列表、审计列表读取通过；普通流量和未注册开发者标记回退公共实例通过。测试登录会话已退出，未新增业务数据。
- 三个 D 容器均 healthy。中间件容器及数据库卷保留，DEV 上 1Panel / Nacos / MySQL 原账号未更改。
- `.env` / `dev.properties` / 私钥及运行文件未进入 Git；暂存内容与本机真实凭证值比对未发现匹配。

## 运行入口

| 组件 | 地址 | 说明 |
| --- | --- | --- |
| 业务网关 | `http://113.44.243.40/` | identity / resources / support API |
| Jenkins | `http://113.44.243.40/jenkins/` | 复用 APISIX 80，无需浏览器访问 18080 |
| HTTPS 镜像仓库 | `registry.113.44.243.40.sslip.io:15000` | registry 认证；目标 Docker 安装 `ci/registry-ca.crt` |
| Nacos | `http://113.44.243.40:8848/nacos` | 三个 D Data ID，DEFAULT_GROUP，public ID 为空 |
| APISIX Dashboard | `http://113.44.243.40:9000` | 管理路由；受代码管理的路由变更需同步回仓库 |

账号密码由管理员提供或从服务器环境文件读取，不写此文档。Jenkins 任务默认不自动发版，团队明确选择分支后手动 Build with Parameters；开发分支推送仍由 GitHub Actions 自动检查。

## 已知边界

- TEST / PROD 仅有模板、发布入口与晋级约束，本次未初始化、部署或修改两台服务器。
- PR #2 尚未合并到后端 main；Jenkins 后端任务当前选择 feat/platform-foundation。
- M1/M2/M3 业务仍未实现，business profile 默认关闭。前端仓库未修改，未来发布清单需扩展前端镜像。
- 个人电脑实际接收服务器流量的网络路径尚未验证；Nacos 元数据和标签逻辑不能穿透 NAT。
- GitHub HTTPS 偶发 TLS/传输超时，最初 checkout 构建失败；网络恢复后 #4 已成功。组织禁止部署密钥，未更改此策略。
- registry 自建 CA 证书有效期一年，私钥仅留服务器；后续可切换受信任 CA / 正式域名。
- registry 的 DEV/Jenkins 内部认证、HTTPS 推送和拉取均已实际通过；工作站到公网 `15000` 的 TLS 握手超时，外部访问尚未通过。TEST/PROD 使用前需验证到 registry 的网络并核对云安全组，此问题不影响已验证的 DEV 发布链路。
- Git 记录的 TEST 验收结论仍需团队实际完成测试。回退恢复应用镜像，不自动回退 Flyway 数据库变更。
- 本次没有安装可观测性采集端，也没有把 OTel 探针塞进应用镜像；基础 JVM/容器健康检查可用。
