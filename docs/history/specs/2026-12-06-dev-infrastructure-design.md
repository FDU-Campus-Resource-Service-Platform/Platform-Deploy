# 开发环境基础设施设计

- 日期：2026-12-06
- 范围：仅 Dev 服务器 `113.44.243.40`
- 目标：让团队成员在本机开发后端，并通过共享网关使用 Dev 上的基础设施和部署服务。

## 已确认的事实

- Dev 系统为 Ubuntu 22.04 LTS，4 个 CPU 核、7.4 GiB 内存、40 GiB 系统盘，目前剩余约 31 GiB。
- Dev 已安装 Docker Engine、Compose V2 和 1Panel `v1.10.34-lts`；Docker 与 1Panel 均设置开机启动。用户要求中间件采用 Wisepen `server` 形态，通过公网地址直连。
- 当前代码只包含 M1、M2、M3 的 Spring Boot 健康检查骨架。后端尚未接入 MySQL、Nacos、Feign 或 Spring Cloud LoadBalancer；尚无可部署的业务数据库 schema。
- 根 POM 管理的 Spring Cloud Alibaba `2023.0.1.0` BOM 使用 Nacos client `2.3.2`。部署的 Nacos server 固定为兼容的 `2.3.2`。
- 当前 GitHub Actions 已执行 JDK 21 Maven 构建和测试。Jenkins 不属于本次开发服的依赖。
- 当前没有生产环境 DNS 域名。

## 目标开发者请求路径

```mermaid
flowchart LR
    Frontend[前端] --> Edge[Dev 公网 APISIX]
    Edge --> Stable[Dev 上的共享后端容器]
    Local[成员本机 IDEA 服务] -->|Feign 与 SSH 本地端口转发| DeveloperGateway[APISIX 开发入口]
    DeveloperGateway -->|明确的 URL 前缀路由| Stable
    Registry[Nacos] -. 服务注册 .-> Stable
    Registry -. APISIX 查询动态服务列表 .-> Edge
    Registry -. APISIX 查询动态服务列表 .-> DeveloperGateway
```

## 目标与非目标

- 安装 Docker Engine、Docker Compose 和 1Panel，为容器化服务提供管理和监控入口。
- 运行持久化的 MySQL、启用鉴权的 Nacos、etcd 和 APISIX。
- 统一浏览器请求及本机开发服务的服务器端 HTTP 入口，网关使用 Nacos 注册的 Dev 容器服务。
- 支持团队统一的 HTTP API 入口。本机 Feign 请求经 SSH 本地端口转发进入 APISIX，由具体的 URL 路径路由到 Dev 上的目标服务。
- 使用 SSH 本地端口转发访问 MySQL、Nacos 配置中心和 1Panel 管理界面，避免将管理端口作为公网服务发布。
- 将服务器组件清单、版本和配置作为独立的、可重复执行的 Compose 部署纳入版本管理。
- 本次不安装 Redis、Kafka 或 Jenkins。这些组件目前没有代码依赖；现有构建继续使用 GitHub Actions。
- 本次不修改公共模块划分、补写业务功能、设计业务 schema 或部署生产和测试环境。只以服务健康检查骨架作为后续可部署能力。
- 没有域名时暂用 HTTP；待确定域名后再开通 HTTPS。

## 架构方案与选择依据

1. **浏览器使用 APISIX，Feign 直接通过 Nacos 与 Spring Cloud LoadBalancer 发现服务。** 这是现有 WisePen 采用的方式。它增加了本机微服务加入共享服务注册、发布个人实例地址和过滤其他成员实例的工作。
2. **前端和微服务统一使用 APISIX。** 前端经公网 APISIX 访问后端。本机微服务经 SSH 转发访问 APISIX 的回环地址，每个 Feign 客户端为其微服务绑定明确的网关 URL 前缀；APISIX 根据路径把请求转发给 Nacos 注册的服务器实例。本机应用从 Nacos 获取配置，但关闭服务注册。

**本次采用方案二。** 这是你选择的“前端与本机微服务统一通过 APISIX”架构。Nacos 只注册服务器上的 Dev 容器实例。本机应用使用 SSH 隧道访问 Dev Nacos 获取配置，但不把自身作为共享服务实例注册。APISIX 根据 URL 前缀将请求映射到明确的 Nacos 服务名，然后从该服务实例中选择服务器容器。这样服务器的路由表不会包含各成员的个人服务，因此不需要 `X-Developer` 路由、LoadBalancer 开发者标签或 WireGuard。

APISIX 使用静态、版本控制的路径表。Dev 入口路径及后续 Feign 地址统一为 `/api/seat/** → platform-seat-service`、`/api/classroom/** → platform-classroom-service`、`/api/maintenance/** → platform-maintenance-service`，并保持该 `/api` 前缀以便后端路由实现符合映射。后续实现应通过 Spring Cloud OpenFeign 为每个服务配置对应的 APISIX 目标 URL。APISIX 在服务器内部依赖 Nacos 自动选择实例。

## 组件与网络边界

| 组件 | 部署与持久化 | 对外访问 |
|---|---|---|
| 1Panel | 宿主机安装，端口 `31630`，随机管理路径 | 公网地址直接访问；UFW 允许 TCP `31630` |
| Docker Engine、Compose | 宿主机安装 | Docker API 不开放远程 TCP 接口 |
| MySQL | Compose 容器及持久化数据 | 独立 Nacos 与项目开发账号；主机 `0.0.0.0:13306` 供授权开发客户端公网访问 |
| Nacos | Compose 单机服务、专用 MySQL 账号、持久化并启用鉴权 | HTTP `8848` 与 gRPC `9848` 绑定 `0.0.0.0`；团队经公网访问，APISIX 经 Compose 网络访问 Nacos |
| etcd | Compose 私有服务网络 | 只对 APISIX 的 Compose 网络可达，不发布宿主机端口 |
| APISIX | Compose 单机网关，配置随仓库版本管理 | 前端访问 `80`；本机 Feign 经 SSH 隧道访问宿主机 loopback 上的独立端口；Admin API 仅 loopback |

- Compose 只发布必要的宿主端口。其他中间件留在独立容器网络。
- 用户指定的 Dev 远端形态开放 SSH `22`、APISIX HTTP `80`、MySQL `13306`、Nacos `8848`/`9848` 和 1Panel `31630`；etcd、APISIX Admin 和 Docker API 不提供公网入口。云安全组也需同步放行这些端口。
- APISIX 公网 HTTP 和供 SSH 转发使用的 loopback 网关端口可进入同一个 APISIX 容器监听端口。APISIX 只向 Nacos 注册的服务器服务转发。
- 本机 Feign 服务调用通过 SSH 隧道使用开发者专用网关端口访问 `localhost`；不同成员均使用相同 URL 路径和路由，但各自隧道独立。
- Nacos 鉴权账号在团队内以受控方式发放；本机 Spring 配置显式关闭发现注册 `spring.cloud.nacos.discovery.register-enabled=false`，同时允许本机 Bootstrap 配置客户端经 `8848`、`9848` 获取共享配置。
- Docker 发布端口可能经过与 UFW 不同的 NAT 路径，因此未授权发布的容器端口须在 Compose 中绑定 `127.0.0.1` 或保持私有网络，不能依赖 UFW 为这些端口补充访问控制。
- APISIX 与 Nacos 之间使用容器网络和 Nacos 鉴权；etcd 与数据库只在受限的项目容器网络中供相应容器访问。
- 创建 Nacos 专用数据库账号，不用 MySQL root 连接 Nacos。业务数据库账号等业务服务接入后再单独创建。
- 运行数据放入 Docker 持久化卷或项目专用持久化目录，禁止删除容器时删除数据卷。

## 实施记录与验证

- 已验证 Dev 为 Ubuntu 22.04.5 LTS，4 vCPU、约 7.4 GiB 内存、40 GiB 根盘。
- Docker 为 `29.1.3`，Compose 为 `2.40.3`。1Panel `v1.10.34-lts` 安装包经 SHA-256 校验后安装。
- Docker Compose 服务 `mysql`、`nacos-db-init`、`nacos`、`etcd` 和 `apisix` 配置有效；四个长期服务均为 healthy，重启策略为 `unless-stopped`。
- MySQL、Nacos、etcd 和 1Panel 的运行数据均不在 Git 中，持久化在 `/srv/platformcloud/dev/` 或 `/opt/platformcloud/1panel/`。服务器部署文件 `/etc/platformcloud/dev.env` 权限为 `0600`；真实凭证不在 Git 管理范围内，本机 `deploy/dev/.env` 也被忽略。
- Nacos 通过独立数据库账号 `nacos_app` 连接 MySQL；项目开发库 `platform_dev` 和独立账号 `platform_dev` 已建立。
- Nacos 登录经 SSH 隧道验证成功。APISIX Admin API 发布在主机 `127.0.0.1:19180`，未带密钥访问返回 `401`，并已建立三条业务服务路由。
- 现已将 MySQL `13306`、Nacos `8848`/`9848` 绑定至 `0.0.0.0`，并在 UFW 放行 `22`、`80`、`13306`、`8848`、`9848`、`31630`。APISIX Admin `19180` 仍绑定 loopback。
- 容器内 Nacos readiness 返回成功；公网对主机 `80`、`8848`、`31630` 发起的 SYN 在工作站侧超时。服务器网卡抓包看到公网 `80` SYN 到达但未看到对 `8848` 的 SYN，指向云安全组或上游网络策略仍拦截公网流量；当前无法从服务器本地修改云安全组。
- 当前尚无已部署的 Java 业务容器。访问 `/api/seat/health` 匹配路由但返回 `503`，原因是 Nacos 中尚无已注册的业务服务实例。待微服务构建部署后再验证业务转发。
- SSH 账户密码曾在对话中分享，建议更换 SSH 密码或启用 SSH 公钥登录，并撤销密码登录。

## 已知限制

- 云厂商安全组控制台当前不可由本地环境访问或核验。需要在安全组放行 TCP `80`、`8848`、`9848`、`13306`、`31630`，并保持 `19180`、`2379` 不对公网放行，之后公网地址才真正可连接。
- 没有域名，暂未配置有效 HTTPS 证书；目前 APISIX 使用 HTTP `80`。
- 项目尚未接入 Nacos、OpenFeign、MySQL 或 APISIX；三条业务路由目前没有可用后端实例。
- 未创建业务数据表、定时任务或业务容器，也未配置自动备份、异地容灾或高可用。
- Dev 为单机 4 核、约 7.4 GiB 内存和 40 GiB 系统盘，适用于开发与集成测试。
- 不安装 Redis、Kafka 或 Jenkins；现有 CI 继续使用 GitHub Actions。暂不部署 WireGuard 或开发者标签流量隔离。
