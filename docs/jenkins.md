# Jenkins 与发布操作

Jenkins 入口：`http://113.44.243.40/jenkins/`。两个仓库各保留自己的 Jenkinsfile：PlatformCloud 负责后端测试与镜像，Platform-Deploy 负责选定服务器的部署。一个页面即可自动串起两个任务。

## 一个入口选择环境

打开 `PlatformCloud` → `Build with Parameters`：

| 参数 | 意义 |
| --- | --- |
| `GIT_REF` | 后端应用分支、Tag 或提交；不改变任务使用的 Jenkinsfile |
| `DEPLOY_IDENTITY_SERVICE` | 构建并按需部署 D 身份权限服务 |
| `DEPLOY_RESOURCE_SERVICE` | 构建并按需部署 D 空间资源服务 |
| `DEPLOY_SUPPORT_SERVICE` | 构建并按需部署 D 通知审计服务 |
| `DEPLOY_CONFIG_REF` | 部署仓库配置版本，通常为 `main` |
| `PUBLISH_IMAGES` | 是否推送镜像并生成 release.json；DEV/TEST 必须勾选，取消时仍构建本地镜像 |
| `DEPLOY_ENVIRONMENT=none` | 只构建，不部署 |
| `DEPLOY_ENVIRONMENT=dev` | 测试、构建、推送镜像，然后自动部署 DEV |
| `DEPLOY_ENVIRONMENT=test` | 测试、构建、推送镜像，然后自动部署 TEST |
| `DEPLOY_ENVIRONMENT=prod` | 不重新构建，读取 TEST 当前版本，等待人工确认，再发布相同镜像到 PROD |

点击 Build 后不需要复制归档链接或再次打开部署任务。PROD 模式的业务版本来自 TEST 当前完整部署记录，忽略 `GIT_REF`、服务勾选和 `PUBLISH_IMAGES`，不构建。生产确认表示操作者已在 TEST 完成功能验收；流水线健康检查不代替功能验收。确认后重新读取 TEST 当前记录，发现服务版本变化时停止本次生产发布。

DEV/TEST 只勾选变更服务时，编译和测试仍覆盖全仓，但只构建、推送和更新所选服务镜像；未选服务保留现有版本。首次部署空环境必须勾选全部三个 D 服务。common、API 契约等共享代码变化时，应同时勾选受影响服务，不自动推断依赖。M1/M2/M3 待部署配置齐备后再接入。

后端构建归档 `release.json` 采用 schemaVersion=2，只包含本次选中服务的镜像 digest 和 `serviceCommits`。部署端将它与目标环境当前版本合并，归档完整的 `deployed-release.json`，同时保存服务器 current/previous/history；每个服务分别记录源码提交。PROD 晋级的是 TEST 实际运行并经人工验收的整套镜像。

仍可独立运行 `Platform-Deploy`：`GIT_REF` 选择部署仓库版本，`ENVIRONMENT` 选择目标服务器，`RELEASE_URL` 指定后端构建归档。PROD 留空时从 TEST 读取；填写时必须匹配 TEST 当前版本。后端 commit、任一 digest 或任一服务源码提交不同都会在生产变更前停止。

## 三台服务器与凭据

| 环境 | 服务器 | Jenkins SSH 凭据 |
| --- | --- | --- |
| DEV | 113.44.243.40 | `platform-dev-ssh` |
| TEST | 1.92.103.87 | `platform-test-ssh` |
| PROD | 123.249.119.155 | `platform-prod-ssh` |

Jenkins 私钥位于 DEV `/etc/platformcloud/ci/{dev,test,prod}.key`；对应公钥已安装到各目标机，主机公钥已通过 SSH 登录核对并记录于 known_hosts。JCasC 管理三套 SSH 凭据、镜像仓库凭据及构建归档读取凭据，不把密码写进 Git。

目标机部署仓库位于 `/opt/platformcloud/Platform-Deploy`。独立 `.env` 启动中间件；六份完整应用 YAML 保存在各自 Nacos，后端容器只传 Nacos 引导信息。TEST/PROD 已信任 registry CA，通过同 VPC 内网登录和拉取镜像。

## 修改流水线后

Jenkins 后端任务通过 `PLATFORM_BACKEND_PIPELINE_REF` 固定流水线定义来源，默认 main；发布验收新流水线时可临时固定到待合并提交。`GIT_REF` 单独选择应用代码。先合并部署仓库和后端仓库的修改，再将固定来源更新为 main。更新 ci/jenkins/casc.yaml 和 jobs.groovy 后，在 Jenkins 的 Configuration as Code 页面重新加载，可刷新任务参数及凭据；无需部署 DEV 应用或重启中间件。本次已经重新加载并核对了环境选择参数。

DEV 业务重新部署由操作者完成：选择 GIT_REF=main、勾选 PUBLISH_IMAGES、选择 DEPLOY_ENVIRONMENT=dev 后 Build。TEST 首次业务发布选择 test；TEST 成功并完成功能验收后选择 prod。

## 触发、版本与回退

GitHub Actions 在 push、PR 及手动运行时检查代码，Jenkins 仍由操作者手动触发，不因合并 main 自动发布。每次操作只更新一个目标环境。先拉取全部固定 digest，应用健康且镜像匹配后才更新 `.runtime/<env>/current.json`，保留 previous 和历史。

同一组已验收镜像从 TEST 晋级 PROD。生产发布记录由 Jenkins 从 TEST 实机读取，不再要求人工复制验收 JSON 到 Git。生产回退仅使用本机 previous 记录，不要求旧版本仍在 TEST 运行。Flyway 数据库变更不随应用镜像回退。

Jenkins 使用宿主 Docker socket，构建任务串行，部署任务也串行。两个 executor 允许后端任务等待部署任务期间执行后者。GitHub HTTPS 偶发拉取超时，需查看失败是否发生在 checkout；不要因网络错误修改凭据或发布正在失败的构建。
