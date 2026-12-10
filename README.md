# Platform-Deploy · 校园资源平台底座

后端 [PlatformCloud](https://github.com/FDU-Campus-Resource-Service-Platform/PlatformCloud)，前端 [PlatformView](https://github.com/FDU-Campus-Resource-Service-Platform/PlatformView)。本仓库统一维护环境与部署，不包含业务实现。

| 路径 | 内容 |
| --- | --- |
| `docker-compose-middleware.yml` | MySQL、Redis、MongoDB、Nacos、etcd、APISIX、Dashboard |
| `docker-compose-app.yml` | 三个 D 服务；M1/M2/M3 预留在 `business` profile，默认不部署 |
| `environments/{dev,test,prod}/env.example` | 三环境地址、数据目录和凭证字段示例 |
| `nacos/configs/` | 各服务 `dev` / `prod` 两种运行方式的模板，发布后地址、密码、Token 全部为字面值 |
| `middleware/apisix/` | Nacos discovery 补丁、网关公共实例筛选 |
| `docker-compose-ci.yml`、`ci/jenkins/` | DEV Jenkins、镜像仓库、JCasC 与任务初始化 |
| `scripts/deploy.py` | 初始化、Nacos、网关、发布、回退、版本查询 |
| `docs/` | 架构、开发和操作说明；历史设计仅供追溯 |

## 团队日常使用

底座、Nacos 配置修正及 M1 座位预约已合并到后端 main。本机互调调整在后端与部署仓库各自的 `feat/local-service-isolation` 分支。DEV 镜像清单和实际验证结果见 `releases/` 与 `docs/verification.md`。

团队开发 M1/M2/M3，通常只需要拉后端和前端仓库。后端 `.env` 只保留 Nacos 地址、用户名、密码、命名空间和 Spring profile；应用数据库地址、账号密码、端口全部从 Nacos 获取。本机各服务设置相同的 `dev.properties` 开发者标识，以 `127.0.0.1` 注册到 `DEVELOPER_<标识>` 服务发现 group，Feign 通过 Nacos 按服务名直连自己的实例；配置仍从 `DEFAULT_GROUP` 读取。本机启动调用链依赖的服务，缺失时返回不可用，不回退服务器或其他开发者实例。普通前端访问 DEV 网关，网关和服务器微服务始终只选择公共容器实例，不回调开发者电脑。

DEV 网关：`http://113.44.243.40/`；Nacos：`http://113.44.243.40:8848/nacos`；Dashboard：`http://113.44.243.40:9000`；1Panel：`http://113.44.243.40:31630/6a64edb37a`。MySQL 公网端口 `13306` 映射容器 `3306`，Redis `6379`，MongoDB `27017`。账号由管理员分发，不在 Git 中。Jenkins 使用 `http://113.44.243.40/jenkins/`，镜像仓库 `registry.113.44.243.40.sslip.io:15000`；镜像仓库新端口需云安全组放行，Jenkins 浏览器入口复用现有 80 端口。

## 初始化一个环境

需要 Linux、Docker Engine/Compose、Python 3.10+、Git。`test` 和 `prod` 的服务器初始化必须在目标机明确执行；模板存在不代表已经部署。

```bash
cp environments/dev/env.example environments/dev/.env
# 填中间件启动凭证，Nacos auth token 应是至少 32 字节密钥的 Base64。
cp environments/dev/business.env.example environments/dev/business.env
# business.env 仅首次初始化 Nacos 时提供初始管理员和内部 Token，不注入 Java 容器。
python3 scripts/deploy.py --env dev middleware-up --build
# 等待中间件健康后，首次调整 Nacos 管理账号密码并把新密码写回 .env。
python3 scripts/deploy.py --env dev database-init
python3 scripts/deploy.py --env dev nacos-publish
python3 scripts/deploy.py --env dev gateway-apply
```

所有持久化数据位于对应环境的 `/srv/platformcloud/<env>`。已有 DEV 的迁移保留原数据目录与 Compose project 名称；应用和中间件分开管理，不使用 `--remove-orphans` 删除另一份 Compose 管理的服务。

## 应用配置归属

与 Wisepen 一致，本机 `SPRING_PROFILES_ACTIVE=dev` 读取 `platform-<service>-service-dev.yaml`，数据库使用 DEV 公网地址；容器设置 `prod` 读取 `*-prod.yaml`，数据库使用 `mysql:3306`。三个 D 服务共六份 Data ID，全部在 `DEFAULT_GROUP`，默认 public namespace ID 为空。服务间采用 Feign + Nacos + Spring Cloud LoadBalancer 直连，不再配置指向 APISIX 的 `identity.service-url` 等地址。

DEV、TEST、PROD 物理服务器分别拥有独立 Nacos；每台 Nacos 内的 dev/prod 表示本机进程/容器两种运行方式，不能把 profile 名称当成三台服务器的身份。后端 `.env` 和 Java 容器中都不传数据库地址、密码、内部 Token、服务 URL、端口。部署仓库的环境文件只负责启动中间件；被忽略的 `business.env` 仅用于首次渲染 Nacos，服务运行不读取它。以后直接在 Nacos 管理实际应用配置。

## 构建、发布和回退

1. Jenkins `PlatformCloud` 任务选择 Git 分支/提交，勾选 D 身份、资源、支撑服务，运行完整 Maven 测试，只构建勾选服务的镜像。`PUBLISH_IMAGES` 控制推送；DEV/TEST 发布时必须勾选。
2. 任务归档 schemaVersion=2 的 `release.json`，包含所选镜像 digest 和逐服务源码提交。`DEPLOY_ENVIRONMENT=dev/test` 自动调用所选环境发布，未选服务保留现有版本；首次部署必须选择全部 D 服务。`none` 只构建；`prod` 忽略服务勾选、不重建，发布 TEST 当前完整版本。
3. Jenkins `Platform-Deploy` 选择目标环境与该归档 URL。DEV 自动执行；PROD 从 TEST 实机读取 current.json，检查后端 commit 和三个 digest 完全一致，并等待人工验收确认。TEST/PROD 基础设施、镜像仓库访问和 SSH 凭据已经准备，首次业务发布由操作者执行。
4. 发布脚本先拉取所选镜像，再只更新选中容器，检查完整应用集合健康。成功保存完整 `.runtime/<env>/current.json`、`previous.json` 和 Jenkins `deployed-release.json`；失败时只回退本次更新服务。common 或 API 契约变化需勾选全部受影响服务。完整参数及操作见 [Jenkins 操作](docs/jenkins.md)。

```bash
python3 scripts/deploy.py --env dev deploy --release releases/approved.json
python3 scripts/deploy.py --env dev status
python3 scripts/deploy.py --env dev rollback
```

同一份 `release.json` 依次进入 DEV、TEST、PROD。业务数据库相互独立。Flyway 在应用启动时更新表结构，应用镜像回退不会自动撤销数据库变更，因此迁移需兼容上一版。正式环境建议定期备份数据库及 Nacos/etcd，恢复操作在离线副本演练后再执行。

## Git 内容与真实配置

提交 Compose、Dockerfile、Jenkinsfile、模板和脚本；不提交 `.env`、密钥、运行日志、容器数据和生成镜像。后端运行所需数据库密码和内部 Token 存在各环境 Nacos；Nacos 自身和中间件启动凭证在服务器环境文件中。首次发布时脚本把模板中的全部地址和凭证渲染成字面值写入 Nacos，并回读核对，不留下运行时 `${...}`。默认只补缺失 Data ID，保留已有控制台配置；重新从模板覆盖必须显式执行 `nacos-publish --override`。日常应用发版不重新导入 Nacos。

镜像仓库采用带认证 HTTPS，团队 CA 公钥为 `ci/registry-ca.crt`。每台目标机把该文件安装到 `/etc/docker/certs.d/registry.113.44.243.40.sslip.io:15000/ca.crt`，再执行 `docker login registry.113.44.243.40.sslip.io:15000`。Jenkins 镜像构建使用宿主 Docker daemon，访问 registry 的客户端同时信任该证书。证书私钥只保存在 DEV 服务器 `/etc/platformcloud/registry-auth/`；Docker API 不开放 TCP。

## 验证

```bash
python3 -m unittest discover -s tests -v
python3 scripts/deploy.py --help
docker compose --env-file environments/dev/env.example -f docker-compose-middleware.yml config --quiet
```

应用 Compose 校验还需提供 `IDENTITY_IMAGE`、`RESOURCE_IMAGE`、`SUPPORT_IMAGE`；发布脚本由 release 自动注入。环境状态和验收记录见 `docs/verification.md`。

TEST/PROD 使用同 VPC 内网访问 DEV registry：`/etc/hosts` 将 registry 域名映射到 `192.168.0.127`，HTTPS CA 和镜像 digest 不变。Jenkins 和 registry 只运行在 DEV。三环境验证结果见 [TEST/PROD 准备记录](docs/test-prod-infrastructure.md)。
