# Jenkins 与发布操作

DEV 运行两条参数化 Pipeline，任务由 `ci/jenkins/jobs.groovy` 自动建立，后端与部署行为在各自仓库 Jenkinsfile 中维护。任务可选择任意分支或固定提交。当前先用手动 Build with Parameters 触发；GitHub Actions 继续执行提交/PR 检查。暂不因每次提交自动发到共享 DEV。

## 一次性准备

- 管理员设置被 Git 忽略的 `ci/.env`，启动 `docker compose --env-file ci/.env -p platformcloud-ci -f docker-compose-ci.yml up -d --build`。
- `/etc/platformcloud/ci/dev.key` 是 Jenkins 到 DEV 的 SSH 私钥，服务器 authorized_keys 配套公钥；known_hosts 保存管理员核验的三台主机指纹。
- Jenkins JCasC 初始化管理员、镜像仓库凭据 `platform-registry`、DEV SSH 凭据 `platform-dev-ssh`、同 Jenkins 归档读取账号 `jenkins-artifact-reader`。
- TEST/PROD 实际启用前，添加 `platform-test-ssh` / `platform-prod-ssh`。各目标机先克隆部署仓库到 `/opt/platformcloud/Platform-Deploy`，准备 `environments/<env>/.env` 和镜像仓库登录。部署脚本不把数据库密码塞进流水线源码。

Jenkins 使用 Docker CLI 访问宿主机 Docker socket，属于服务器管理员工具。构建任务串行，同一环境部署任务也串行。两个 executor 允许后端等待部署任务期间运行该部署，避免相互等待。

## 版本选择

后端任务 `GIT_REF` 控制构建源码，`PUBLISH_IMAGES` 控制是否发布镜像，`DEPLOY_DEV` 控制是否更新 DEV。测试失败立即停止，不构建/部署。发布任务接收归档 `release.json`，不会重新编译代码。部署配置通过 Git 提交固定到目标机。

TEST 验收后将发布记录复制到 `releases/approved/<backendCommit>.json`，加上 `testedEnvironment: "test"` 和验收说明，再通过 Git 评审提交。PROD 脚本检查此记录与待发布的三个 digest 完全一致，Jenkins 发布阶段还需人工确认。记录存在表示团队记录了验收结论，不替代实际功能测试。前端目前仍在独立业务开发，其流水线接入时应扩展发布记录与前端 Compose，不虚构现有前端发布成功。

## 网络与首次构建

DEV 采用当前可达的国内 Maven 和插件镜像；Jenkins 核心固定 `2.580.3`，`plugins.lock.yaml` 固定全部 74 个插件及显式下载 URL。GitHub HTTPS 在这台服务器上有间歇性 TLS 中断，任务的失败日志会明确显示 checkout 阶段；重试前先检查连接。组织禁止部署密钥，因此不配置 SSH 绕过策略。Maven 依赖缓存持久化在 Jenkins home，首次下载较慢。

公网入口 `http://113.44.243.40/jenkins/` 经 APISIX 转发，Jenkins 使用 `/jenkins` context path；不依赖浏览器访问新开放端口。安装 CI 组件运行 `sudo bash scripts/prepare-ci.sh`，已有环境文件的值不会被脚本重置。
