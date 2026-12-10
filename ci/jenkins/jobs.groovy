def organization = 'https://github.com/FDU-Campus-Resource-Service-Platform'
['PlatformCloud', 'Platform-Deploy'].each { repo ->
    pipelineJob(repo) {
        description("由 Platform-Deploy 初始化；源码 ${organization}/${repo}")
        parameters {
            stringParam('GIT_REF', 'main', '构建分支或提交')
            if (repo == 'PlatformCloud') {
                booleanParam('PUBLISH_IMAGES', true, '测试通过后推送三个 D 服务镜像')
                choiceParam('DEPLOY_ENVIRONMENT', ['none', 'dev', 'test', 'prod'], 'none 仅构建；dev/test 构建后部署；prod 发布 TEST 当前版本')
            } else {
                choiceParam('ENVIRONMENT', ['dev', 'test', 'prod'], '目标环境')
                stringParam('RELEASE_URL', '', '后端构建产出的 release.json 地址；PROD 留空使用 TEST 当前版本')
            }
        }
        definition {
            cpsScm {
                scm { git { remote { url("${organization}/${repo}.git") }; branch('${GIT_REF}') } }
                scriptPath('Jenkinsfile')
                lightweight(false)
            }
        }
        logRotator { numToKeep(20) }
    }
}
