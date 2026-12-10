# 底座验收记录

日期：2026-12-10；以下为最初 DEV 验收记录。后续 TEST/PROD 基础设施准备见 [三环境准备记录](test-prod-infrastructure.md)，其结论更新此处原有的“TEST/PROD 未初始化”状态。

## 已完成

- 后端 common、三个 D 服务及统一 Dockerfile / Jenkinsfile 已通过 PR #2 合并到 main。Nacos 配置归属修正在 `fix/nacos-runtime-config`，对应 [PR #3](https://github.com/FDU-Campus-Resource-Service-Platform/PlatformCloud/pull/3)，尚待团队合并。
- 本地 JDK 21 Maven 全仓 verify 成功；GitHub 后端 CI 成功。
- 独立 Platform-Deploy 仓库已建立，GitHub 配置 CI 成功。DEV/TEST/PROD 两类 Compose 共六份解析均通过。
- 发布脚本 6 项测试成功，覆盖可变镜像拒绝、拉取失败不替换运行服务、健康失败恢复上一版、PROD 缺少 TEST 验收记录时停止、六份 Nacos 模板渲染及保留控制台已有配置。
- Jenkins 2.580.3 及固定 74 个插件成功启动，JCasC 建立管理员、凭据和两个任务。两个 Jenkinsfile 都通过运行中 Declarative compiler 校验。
- Jenkins `PlatformCloud #6` SUCCESS：完整测试、三个镜像构建、HTTPS registry 推送、digest 发布记录归档。#5 因 GitHub 拉取超时失败，重试后 #6 成功。
- Jenkins `Platform-Deploy #2` SUCCESS：固定部署配置版本 `6273819`，拉取 #6 归档的三个 digest，更新 DEV 应用并通过健康和镜像版本核对。
- 当前后端版本 `ce923db1529d1771a80b0d8836beadad7ae3412f`；镜像清单见 `releases/dev-nacos-config.json`，底座首次发布保留在 `releases/dev-foundation.json`。当前/上一版及历史在服务器 `.runtime/dev/`。
- 公网登录页 `http://113.44.243.40/jenkins/login` 返回 200；Nacos / APISIX Dashboard 沿用现有地址。
- DEV 登录、当前用户、角色、资源目录、通知列表、审计列表读取通过；普通流量和未注册开发者标记回退公共实例通过。测试登录会话已退出，未新增业务数据。
- 三个 D 容器均 healthy。中间件容器及数据库卷保留，DEV 上 1Panel / Nacos / MySQL 原账号未更改。
- 后端 `.env.example` 及本机 `.env` 只保留 Nacos 地址、用户名、密码、命名空间和 Spring profile。容器实际环境只传 Nacos 引导信息、profile 和时区，没有数据库、内部 Token 或服务调用地址。
- 直接调用 Nacos API 写入并回读六份完整 YAML：每个 D 服务各有 `dev` / `prod` 两份。数据库地址、密码、服务 URL 和应用 Token 均为实际值，无运行时 `${...}`；本机 dev 使用公网地址，容器 prod 使用容器网络地址。
- 原三份不带 profile 的 Data ID 已备份并删除；删除后重启三个服务，均重新启动成功并 healthy，Nacos 注册记录健康。客户端仍会尝试读取缺省 Data ID 并记录空配置警告，实际配置来自 `*-prod.yaml`。
- `.env` / `dev.properties` / 私钥及运行文件未进入 Git；暂存内容与本机真实凭证值比对未发现匹配。

## 运行入口

| 组件 | 地址 | 说明 |
| --- | --- | --- |
| 业务网关 | `http://113.44.243.40/` | identity / resources / support API |
| Jenkins | `http://113.44.243.40/jenkins/` | 复用 APISIX 80，无需浏览器访问 18080 |
| HTTPS 镜像仓库 | `registry.113.44.243.40.sslip.io:15000` | registry 认证；目标 Docker 安装 `ci/registry-ca.crt` |
| Nacos | `http://113.44.243.40:8848/nacos` | 六份 D 服务 YAML，DEFAULT_GROUP，public ID 为空 |
| APISIX Dashboard | `http://113.44.243.40:9000` | 管理路由；受代码管理的路由变更需同步回仓库 |

账号密码由管理员提供或从服务器环境文件读取，不写此文档。Jenkins 任务默认不自动发版，团队明确选择分支后手动 Build with Parameters；开发分支推送仍由 GitHub Actions 自动检查。

## 已知边界

- TEST / PROD 仅有模板、发布入口与晋级约束，本次未初始化、部署或修改两台服务器。
- PR #3 尚未合并到后端 main；DEV 已部署该 PR 的配置修正版，团队需先使用 `fix/nacos-runtime-config`，合并后再更新 main。
- 本机仅注入五个引导字段的启动探测已成功读取 Nacos dev YAML，但随后 MySQL 公网握手超时，尚未完成本机服务启动验收。服务器 loopback 的 `13306` 可以收到 MySQL 握手，DEV 容器的数据库连接及 API 调用正常；本机到公网 `13306` 的数据库链路仍需排查。
- 本次配置迁移前的旧镜像依赖原 Data ID 和 Compose 环境变量，不能只替换镜像完成跨迁移回退。旧运行配置保存在服务器 `.runtime/dev/nacos-migration-backup/`；回退至首次底座版本时必须同时恢复该目录中的 Compose 和 Nacos 备份。后续使用新配置规范的版本可走常规镜像回退。
- M1/M2/M3 业务仍未实现，business profile 默认关闭。前端仓库未修改，未来发布清单需扩展前端镜像。
- 个人电脑实际接收服务器流量的网络路径尚未验证；Nacos 元数据和标签逻辑不能穿透 NAT。
- GitHub HTTPS 偶发 TLS/传输超时，最初 checkout 构建失败；网络恢复后 #4 已成功。组织禁止部署密钥，未更改此策略。
- registry 自建 CA 证书有效期一年，私钥仅留服务器；后续可切换受信任 CA / 正式域名。
- registry 的 DEV/Jenkins 内部认证、HTTPS 推送和拉取均已实际通过；工作站到公网 `15000` 的 TLS 握手超时，外部访问尚未通过。TEST/PROD 使用前需验证到 registry 的网络并核对云安全组，此问题不影响已验证的 DEV 发布链路。
- Git 记录的 TEST 验收结论仍需团队实际完成测试。回退恢复应用镜像，不自动回退 Flyway 数据库变更。
- 本次没有安装可观测性采集端，也没有把 OTel 探针塞进应用镜像；基础 JVM/容器健康检查可用。

## 后续三环境准备更新

TEST/PROD 中间件及 1Panel 已安装，独立 Nacos YAML、网关路由、registry 内网访问及 Jenkins SSH 凭据已验证。两个环境尚未启动业务服务，DEV 应用未更新。流水线改为 DEPLOY_ENVIRONMENT 选择环境，PROD 使用 TEST 当前镜像并人工确认；修改后的流水线已通过 Jenkins 语法校验。完整记录和入口见 [TEST/PROD 基础设施准备](test-prod-infrastructure.md)。

## 本机联调调整验收

此节更新前文关于服务间网关调用、个人电脑回连及当前 DEV 版本的结论。后端 PR #3 已合并；本次修改在两个仓库的 `feat/local-service-isolation` 分支，尚待团队合并。

- 参考 Wisepen 的 Feign 服务名发现、common LoadBalancer 和 `dev.properties`。个人进程只调用同标识的本机服务，服务器只调用公共实例；未部署服务器到个人电脑的反向通道。
- 个人服务注册 `127.0.0.1`，服务发现 group 为 `DEVELOPER_<标识>`；配置仍从 `DEFAULT_GROUP` 读取。本机缺少依赖时返回服务不可用，不回退服务器或其他开发者实例。实机探测确认不同个人 group 可同时保留相同 IP/端口；只换 cluster 会覆盖，已排除该路径。
- 身份、资源、支撑 API 的 Feign 契约已移除固定网关 URL。DEV Nacos 四份 resource/support YAML 中旧 `identity.service-url` 已删除并回读；数据库密码和业务 Token 保留。
- APISIX 的六条服务路由只选择无 developer 标签的公共实例。真实 Lua 测试覆盖请求携带开发者标识及仅剩个人实例两种情况，分别选择服务器和返回 503。
- 本机全仓 `mvn clean verify` 成功；个人 group 修正后 common 11 项测试通过，Jenkins `PlatformCloud #9` 对最终后端提交再次完成全仓验证、构建、推送和归档。
- 两个独立本机 Java 进程通过 DEV Nacos 完成支撑服务到身份服务的 Feign 授权调用。探测使用隔离 H2 数据库并关闭 Nacos 配置加载，验证实际注册、发现和本机 HTTP 调用；不能据此认定公网 MySQL 链路已恢复。临时进程已停止。
- Python 部署测试 8 项、三环境六组 Compose 校验、真实 APISIX 容器 Lua 测试 2 项通过。
- Jenkins `Platform-Deploy #4` SUCCESS。DEV 当前后端 `a67d12e060af99d6138a0ffd0392301869b77368`，发布配置 `4828b391e0d4148153e4812cf8b23d0bcf25ac09`，镜像清单见 `releases/dev-local-service-isolation.json`；三个 D 容器 healthy，公共 Nacos 注册健康。
- 网关登录、当前用户、角色、资源目录、通知及审计读取通过；请求携带 `X-Developer` 时仍返回 baseline，支撑服务的身份授权直连成功。探测会话已退出。
- 本次仅更新 DEV 应用、DEV Nacos 和 DEV 网关，未修改 TEST/PROD 实机。服务器原有 Jenkins 配置与仓库一致，切换前已备份并保存 Git stash，未丢弃。

当前边界：本机仍需验证通过真实 DEV MySQL 的完整启动；前文记录的公网握手超时不能由本次 H2 探测排除。M1 代码已合并，但本次发布清单仍仅包含三个 D 服务，未启动 M1 容器。本机调试 M1 时应同时启动身份和资源服务。


## 参数化 CI/CD 验收（2026-12-10）

- 一套 DEV Jenkins 和 registry；后端页面统一为 GIT_REF、DEPLOY_ENVIRONMENT、PUBLISH_IMAGES 和三个 D 服务勾选。旧 DEPLOY_DEV 移除；DEPLOY_CONFIG_REF 已从日常页面隐藏，由管理员环境变量固定。
- 两份 Jenkinsfile 通过运行中 Declarative compiler 校验。镜像清单 3 项测试、部署脚本 14 项测试通过；两个仓库 GitHub CI 均通过。部分发布、首次环境全量要求、未选服务保留、失败仅回退选中服务、PROD 完整 TEST 版本约束已覆盖。
- GitHub 拉取曾连续超时（#10～#12）。后续系统 DNS 下的 GitHub 访问恢复，#13 在未关闭 TLS 校验、未添加固定 IP 的情况下成功完成；不能据此保证今后网络不再波动。
- PlatformCloud #13 SUCCESS，自动触发 Platform-Deploy #5 SUCCESS。只构建、推送和发布支撑服务，输入归档只有 support 镜像；部署端保存 schemaVersion=2 的完整三服务清单和逐服务源码提交。
- 对照发布前快照，身份和资源服务的容器 ID、启动时间、镜像均未变化；仅支撑服务容器及镜像更新，三个服务均 healthy。登录、当前用户、角色、资源目录、通知、审计接口及退出会话通过。
- 后端 feat/parameterized-cd 已同步 main 并解决流水线冲突，两个 PR 可合并。完成合并前，服务器流水线定义固定到已验证提交，部署配置通过管理员环境变量固定到功能分支；合并后管理员再切换两个来源为 main。
- 本次未触发 TEST/PROD 业务发布；生产晋级的首次实际验收仍需 TEST 功能验收及人工确认。M1/M2/M3 尚未加入本次发布选择。

- 最终页面去除管理员部署版本参数后，PlatformCloud #14 SUCCESS：固定新流水线定义，应用选择 main（29f5f59），只勾选 support；主分支应用代码不影响新流水线参数。自动调用 Platform-Deploy #6 SUCCESS，部署配置 727bad4，输出完整 deployed-release.json。
- #14/#6 后再次核对 identity/resource 容器 ID 未变，support 独立更新且三服务 healthy；本轮完整部署记录见 releases/dev-parameterized-cd.json。当前 support 源码为 29f5f59，identity/resource 保留 a67d12e，逐服务版本已准确记录。
