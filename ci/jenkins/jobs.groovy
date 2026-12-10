def organization = 'https://github.com/FDU-Campus-Resource-Service-Platform'
['PlatformCloud', 'Platform-Deploy'].each { repo ->
    pipelineJob(repo) {
        description("由 Platform-Deploy 初始化；源码 ${organization}/${repo}")
        parameters {
            stringParam('GIT_REF', 'main', repo == 'PlatformCloud' ? '后端应用分支或提交；流水线定义保持固定' : '部署配置分支或提交')
            if (repo == 'PlatformCloud') {
                choiceParam('DEPLOY_ENVIRONMENT', ['none', 'dev', 'test', 'prod'], 'none 只构建；dev/test 构建后部署；prod 晋级 TEST 当前整套版本')
                booleanParam('PUBLISH_IMAGES', true, '推送镜像并归档 release.json；部署 DEV/TEST 时必须勾选')
                booleanParam('DEPLOY_IDENTITY_SERVICE', true, '构建并按需部署 D 身份权限服务')
                booleanParam('DEPLOY_RESOURCE_SERVICE', true, '构建并按需部署 D 空间资源服务')
                booleanParam('DEPLOY_SUPPORT_SERVICE', true, '构建并按需部署 D 通知审计服务；PROD 忽略三项服务勾选')
                stringParam('DEPLOY_CONFIG_REF', System.getenv('PLATFORM_DEPLOY_CONFIG_REF') ?: 'main', 'Platform-Deploy 配置版本，使用管理员设置的默认版本即可')
            } else {
                choiceParam('ENVIRONMENT', ['dev', 'test', 'prod'], '目标环境')
                stringParam('RELEASE_URL', '', '后端构建产出的 release.json 地址；PROD 留空使用 TEST 当前版本')
            }
        }
        definition {
            cpsScm {
                scm { git {
                    remote { url("${organization}/${repo}.git") }
                    branch(repo == 'PlatformCloud' ? (System.getenv('PLATFORM_BACKEND_PIPELINE_REF') ?: 'main') : '${GIT_REF}')
                } }
                scriptPath('Jenkinsfile')
                lightweight(false)
            }
        }
        logRotator { numToKeep(20) }
    }
}
