# DEV 环境 D 层基础模块设计

- 日期：2026-12-10
- 范围：PlatformCloud 单仓库；仅 DEV 配置与服务发现
- 目标：在不实现 M1/M2/M3 业务功能的前提下，建立 `platform-common` 和 D 层三个服务的清晰 Maven 边界，并明确三个服务如何接入 DEV Nacos。

## 目标与非目标

目标：

- 保持一个 Git 仓库和当前 Maven 聚合构建。
- 将顶层模块收敛为一个公共代码库和三个 D 层服务：身份权限、空间主数据、平台支撑（通知与审计）。
- 每个运行服务沿用已有 `*-api` / `*-biz` 形态，具备独立启动入口和健康检查。
- 三个 D 服务使用明确的 Nacos 服务名，在 DEV 环境注册；DEV 配置模板不包含真实凭证并纳入版本控制。
- 确认 `platform-common` 不注册到 Nacos，也不依赖任何业务服务。

非目标：

- 不实现登录、RBAC 规则、空间 CRUD、通知发送或审计持久化等业务功能。
- 不调整 M1、M2、M3 模块及其行为。
- 不在本次处理 Test/Prod 配置，不改动或部署服务器。
- 不在没有 API 契约前确定 D 服务的公网路由路径。
- 不拆出独立通知服务和审计服务；它们首版同属 `platform-support-service`，内部接口和数据边界保持分离。

## 模块结构

```text
PlatformCloud/
├── platform-common/                  # Maven 公共库，不是运行服务
├── platform-identity-service/        # 身份与权限
│   ├── platform-identity-api/
│   └── platform-identity-biz/
├── platform-resource-service/        # 校区、楼宇、楼层、房间、座位等空间主数据
│   ├── platform-resource-api/
│   └── platform-resource-biz/
└── platform-support-service/         # 通知与操作审计，共用部署单元
    ├── platform-support-api/
    └── platform-support-biz/
```

根 POM 聚合以上四个顶层模块，并保留现有 M1/M2/M3 工程。公共模块只放稳定且实际被多个服务需要的技术基础能力；业务身份、空间、通知、审计的实体、契约和持久化均留在各自 D 服务。不要为了让模块“看起来完整”向 common 预填一次性抽象。

三个 D 服务沿用现有服务骨架惯例：API 子模块依赖 common；Biz 子模块负责 Spring Boot 启动、运行依赖、DEV 应用配置和健康端点。首阶段只确认模块边界和可启动性，不新增业务 API 或数据库表。

## DEV Nacos 约定

需要区分**服务注册**与**配置中心 Data ID**：

- 服务启动并启用 Nacos Discovery 后，三个 Biz 应用分别自动注册 `platform-identity-service`、`platform-resource-service`、`platform-support-service`。注册记录由客户端产生，无需预先手动创建三条服务。
- 配置中心首版使用三份 DEV 应用级配置，Data ID 分别为 `platform-identity-service.yaml`、`platform-resource-service.yaml`、`platform-support-service.yaml`，Group 使用 `DEFAULT_GROUP`，控制台显示的默认 Namespace 为 `public`，其客户端 namespace ID 为空。
- 配置模板放在仓库的 `deploy/dev/nacos/configs/`，仅包含无密钥的服务端口、应用 profile 等 DEV 默认值；真实凭证仍通过已忽略的 DEV `.env` 或服务器运行环境注入。是否由脚本自动导入模板到 Nacos 属于本设计待确认的实现范围。
- 本轮不创建 `platform-common.yaml`：common 不是应用，不需要 Nacos 应用配置；若之后确有重复且稳定的跨服务配置，再单独提取共享 Data ID。
- 当前 Biz 模块尚未接入 Nacos 客户端，因此要实现以上目标，需为三个 Biz 引入版本由现有 Spring Cloud Alibaba BOM 管理的 Nacos Discovery/Config 启动依赖，并提供 DEV 接入设置。服务注册仅在 DEV Nacos 可达且客户端启动配置正确时成立。

## 设计阶段事实与约束

以下仓库状态和非目标记录设计批准时的快照。随后任务明确扩展为实现 common 与 D 层的可用基础能力并部署、联调 DEV；本节不能用来代表最终交付状态。

- 当前根 POM 聚合 `platform-common` 和 M1/M2/M3；三个业务服务均已拆成 `api` / `biz` 子模块。
- 当前 `platform-common` 只有 Lombok 依赖；M1/M2/M3 Biz 只有 Spring Web、Actuator、Test，应用 YAML 设置独立端口和 `spring.application.name`，尚未引入 Nacos 客户端。
- DEV Compose 中 Nacos 为 2.3.2；APISIX discovery 当前使用 `public` namespace 和 `DEFAULT_GROUP`，并已为 M1/M2/M3 配置服务发现路由。
- 现有 `deploy/dev/.env` 不得读取其真实值写入模板或文档；仅检查 `.env.example` 与忽略规则。
- 仓库工作区已有未提交改动。本次实现必须保留这些改动，只修改本设计涉及的文件。

## 方案选择

1. **D 职责全部留在 `platform-common`**：初期模块少，但公共代码库会与账号、空间、通知、审计业务边界混淆，也没有独立运行与持久化边界。
2. **身份、资源、支撑三个 D 服务，common 作为共享 Maven 库**：运行边界清楚，通知/审计暂共用一个部署单元；改动量与当前项目规模相称。采用此方案。
3. **身份、资源、通知、审计拆成四个独立 D 服务**：边界最细，但当前增加两个服务的部署、监控和联调开销，没有已知负载或团队组织要求支持该拆分。

## 留给实施者的决定

- 具体 Nacos 客户端依赖及 Spring Boot 3.2.4 / Spring Cloud Alibaba 2023.0.1.0 兼容配置，按当前 BOM 和仓库已用方式实现并验证。
- DEV YAML 中保留环境变量覆盖，避免将凭证或具体服务器地址写入 Git。
- 不改现有 M 服务端口、应用名或 API 契约。
- Nacos 配置模板同步导入方式若现有初始化脚本不支持，可先仅提交可人工导入的模板与 Data ID 说明；不得声称配置已在服务器上创建。

## 后续实施结果

随后获批的工作将此设计扩展为 D 层基础业务 API 与 DEV 容器部署，结果如下：

- `platform-common` 已提供 Wisepen 风格的 `R` / `PageR`、`IResult` / `ResultKey` / `ErrorReason`、`CommonError`、`PermissionError`、`ServiceException`、审计实体及 MyBatis 自动填充。
- 三个 D 服务已实现身份与 RBAC、空间静态目录、站内通知和操作审计；各自维护数字 `*Error` 枚举和 Flyway v1 数据库迁移。
- Nacos 以三个 `platform-*-service.yaml` 保存实际运行配置；仓库只保存占位模板，忽略真实 `deploy/dev/.env`。服务间鉴权 Feign 请求经 APISIX；本地 D 服务可按 Wisepen 风格在被忽略的 `dev.properties` 中设置开发者标识，以 Nacos 元数据注册个人实例，由 Feign 的 `X-Developer` 与 APISIX 实现按开发者选实例，缺少个人服务时回退到 DEV 容器。实际访问个人实例仍要求 Dev 服务器能直连开发者电脑公布的 IP 和服务端口。
- 三个服务使用独立 MySQL schema 并作为内网 Docker 容器部署，注册到 DEV Nacos；APISIX 为三组 D API 配置路由。
- JDK 21 / Maven 3.9 下，全仓 `clean verify` 通过；DEV 公网端到端验证通过身份登录、资源目录读写、通知读写和审计读写。
- 实现只涉及 common 和三个 D 服务，M1/M2/M3 业务代码与 Test/Prod 环境没有纳入此项实施。
