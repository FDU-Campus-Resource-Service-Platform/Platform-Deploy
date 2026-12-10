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

PROD 的发布确认不会自动检查人工测试结论，管理员需选择已经在 TEST 验收的同一份归档。前端目前仍在独立业务开发，其流水线接入时应扩展发布记录与前端 Compose，不虚构现有前端发布成功。
