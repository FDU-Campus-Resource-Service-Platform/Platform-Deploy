# TEST / PROD 基础设施准备

日期：2026-12-10。此次安装 TEST 和 PROD 基础设施、更新 CI/CD；未重新部署 DEV 应用，也未启动 TEST/PROD 业务服务。

## 已运行组件

两台均为 Ubuntu 22.04，Docker 29.1.3、Compose 2.40.3，与 DEV 一致。1Panel v1.10.34-lts；MySQL 8.0.44、Redis 7、MongoDB 7、Nacos 2.3.2、etcd 3.5.21、APISIX 3.8.0、Dashboard 3.0.1。公开中间件镜像固定为 DEV 实际运行的 digest；APISIX 自定义镜像也从 DEV 同步并核对 image ID。

| 入口 | TEST | PROD |
| --- | --- | --- |
| APISIX 业务入口 | `http://1.92.103.87/` | `http://123.249.119.155/` |
| Nacos | `http://1.92.103.87:8848/nacos/` | `http://123.249.119.155:8848/nacos/` |
| Dashboard | `http://1.92.103.87:9000/` | `http://123.249.119.155:9000/` |
| 1Panel | `http://1.92.103.87:31630/platform-test` | `http://123.249.119.155:31630/platform-prod` |
| MySQL | `1.92.103.87:13306` | `123.249.119.155:13306` |
| Redis | `1.92.103.87:6379` | `123.249.119.155:6379` |
| MongoDB | `1.92.103.87:27017` | `123.249.119.155:27017` |

数据库和 Nacos 数据独立位于 `/srv/platformcloud/{test,prod}`，Compose project 分别为 platformcloud-test、platformcloud-prod。实际凭据位于各目标机被忽略的 `environments/<env>/.env`，初始业务 Token 位于 business.env，应用运行直接读取本机 Nacos 完整 YAML。管理员分发登录信息，Git 不保存真实密码。

## 配置与资源

- 各环境创建 platform_identity、platform_resource、platform_support 空库；业务表由首次应用启动时的 Flyway 创建。
- 各 Nacos 保存三个 D 服务各自的 dev/prod YAML，共六份，地址与凭据均为字面值。prod profile 使用容器 DNS；dev profile 使用该环境主机地址。
- 各 APISIX 创建六条服务路由，TEST/PROD 不配置个人开发者隔离，且没有 Jenkins 路由。M1/M2/M3 路由预留，业务未启动。
- TEST 为 8GB、PROD 为 4GB；两台增加 2GB swap。中间件沿用 DEV 内存设置；尚未进行业务负载和容量测试。
- Jenkins 和 registry 集中位于 DEV；目标机通过 registry 域名到内网 192.168.0.127 的映射拉取镜像，HTTPS CA 不变。三套 SSH 凭据均已加入 Jenkins。

## 验证与首次业务发布

中间件健康、六份 Nacos 配置回读、路由数量及无个人隔离已验证；三个公网管理页面均 HTTP 200。两台已通过 registry 登录及三个 D 服务固定 digest 镜像拉取，未因此启动应用容器。Jenkins 容器实际 SSH 到两台服务器成功，修改后的两份 Jenkinsfile 已通过运行中 Declarative compiler 校验。

业务 API 当前 HTTP 503，因为未部署 D 服务。合并两仓库的 CI/CD 修改后，操作者在 PlatformCloud 任务选择 test 完成首次 TEST 业务发布并验收，再选择 prod 晋级。DEV 重新发布同样由操作者选择 dev 执行。当前没有 TEST 功能验收或 PROD 正式发布成功的结论。
