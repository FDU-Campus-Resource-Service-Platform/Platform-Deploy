# 项目底座及实施计划

用户已确认沿用 Wisepen 的非业务架构，并采用独立 Platform-Deploy 仓库。

## 范围和选择

后端维护统一 Java Dockerfile、Jenkinsfile、Maven 测试与无密钥开发配置示例。部署仓库维护中间件与应用 Compose、三套环境、Nacos 和 APISIX、Jenkins 初始化、发布记录与说明。相较继续把部署混放后端，独立仓库可统一前后端版本与运维；相较复制 Wisepen 单机 local 镜像方案，使用镜像仓库可把同一个 digest 晋级到 TEST/PROD。

DEV 使用现有 113.44.243.40；TEST 1.92.103.87、PROD 123.249.119.155 本次仅准备模板和发布入口，不初始化或覆盖数据。DEV 增加 Jenkins 与带认证镜像仓库。普通 HTTP 端口供开发团队访问，Docker API 不暴露。镜像仓库先部署 DEV；同一组织公网仓库仅跟踪模板，不包含实际密码。

## 实施顺序

1. 迁移部署文件、历史运维文档，保留 Java 编码规范在后端；保留未被 Git 跟踪的原部署目录作为本机迁移备份。
2. 后端测试通过后用统一 Dockerfile 构建三个 D 镜像，镜像标记 Git 提交，发布记录固定 digest。
3. 部署任务校验发布记录、提前拉取全部镜像，保存当前/上一版，更新三个 D 容器并检查健康端点，失败回退应用镜像。
4. Jenkins 使用 JCasC 和 Job DSL 初始化两个任务：后端构建、环境发布。TEST/PROD 使用同一发布记录；PROD 增加发布确认。
5. 推送两个仓库、创建后端 PR；DEV 跑实际流水线，验证注册、普通网关请求和有 developer 标记时回退共享实例。

## 验收边界

所有 Compose 三环境均可解析；后端全仓 verify；发布记录校验和失败回退测试；DEV 实际构建、推送镜像、部署、接口检查；凭证与生成物不跟踪。TEST/PROD 的实际初始化、个人电脑网络反向连通和前端业务实现明确记录为后续工作。基础镜像和 Jenkins 插件版本在成功构建后记录锁文件。

## 2026-12-10 后续范围更新

根据新指令实际初始化 TEST 与 PROD 基础设施；Jenkins 和 registry 留在 DEV，三环境独立保存数据和 Nacos 配置。将后端 DEPLOY_DEV 开关替换为 DEPLOY_ENVIRONMENT 选择框，DEV/TEST 构建后调用部署任务；PROD 晋级 TEST 当前镜像，不重建，并由操作者确认验收。相较每次重建 PROD，这保证生产镜像与 TEST 一致；相较人工复制 release.json，自动读取 TEST 实际部署记录减少操作步骤。DEV 应用及首次 TEST/PROD 业务发布由操作者执行。

## 本机联调边界更新

用户确认参考 Wisepen 的 Feign 服务名发现、common 自定义 LoadBalancer 和 `dev.properties` 开发者标识。当前联调范围限定为个人电脑上的微服务互调，不建设服务器到个人电脑的反向通道。与 Wisepen 有意保留的差别是：本机缺少依赖时直接返回不可用，不回退可能无法直达的服务器容器地址；服务器也不因 `X-Developer` 选择个人实例。

个人实例统一以 `127.0.0.1` 和 developer 元数据注册，服务发现 group 为 `DEVELOPER_<标识>`，避免不同电脑的同端口实例互相覆盖；配置 group 仍为 `DEFAULT_GROUP`。实机验证确认仅使用不同 cluster 不能解决同 IP/端口的覆盖问题，未采用该路径。服务间 LoadBalancer 根据调用进程的身份筛选：个人进程仅选择同标识实例，服务器进程仅选择公共实例。APISIX 始终只选择无 developer 标签的实例；本机不经远端网关调用本机依赖。数据库、Nacos 等共享中间件仍在 DEV，由 Nacos dev YAML 提供连接配置。

验证覆盖真实本机 HTTP + Feign 选择、缺少本机依赖、服务器收到开发者标记、Lua 网关排除个人实例、全仓 Maven verify，以及 DEV 三个 D 容器更新后的接口调用。本次只更新 DEV 应用、DEV 网关和 DEV Nacos，不修改 TEST/PROD 实机。
