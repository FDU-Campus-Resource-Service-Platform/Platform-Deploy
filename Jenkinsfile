pipeline {
    agent any
    options { disableConcurrentBuilds(); timestamps(); timeout(time: 20, unit: 'MINUTES') }
    parameters {
        string(name: 'GIT_REF', defaultValue: 'main', description: '部署配置分支或提交')
        choice(name: 'ENVIRONMENT', choices: ['dev', 'test', 'prod'], description: '目标环境')
        string(name: 'RELEASE_URL', defaultValue: '', description: '后端构建归档地址；PROD 留空使用 TEST 当前版本')
    }
    stages {
        stage('Read release') {
            steps {
                script {
                    def hosts = [dev: 'dev.platform.internal', test: '1.92.103.87', prod: '123.249.119.155']
                    env.TARGET_HOST = hosts[params.ENVIRONMENT]
                    env.DEPLOY_COMMIT = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                    env.ENVIRONMENT = params.ENVIRONMENT
                    if (params.ENVIRONMENT == 'prod') {
                        // 从 TEST 的实际部署记录读取版本；不凭用户填写的标记判断是否经过 TEST。
                        withCredentials([sshUserPrivateKey(credentialsId: 'platform-test-ssh', keyFileVariable: 'SSH_KEY', usernameVariable: 'SSH_USER')]) {
                            sh '''
                                scp -i "$SSH_KEY" -o UserKnownHostsFile=/run/platform-ci/known_hosts -o StrictHostKeyChecking=yes \
                                  "$SSH_USER@1.92.103.87:/opt/platformcloud/Platform-Deploy/.runtime/test/current.json" tested-release.json
                            '''
                        }
                        if (!params.RELEASE_URL.trim()) { sh 'cp tested-release.json release.json' }
                    }
                    if (params.RELEASE_URL.trim()) {
                        if (!params.RELEASE_URL.startsWith(env.JENKINS_URL + 'job/PlatformCloud/')) {
                            error('请选择当前 Jenkins 后端构建归档的 release.json 地址')
                        }
                        def artifactUrl = params.RELEASE_URL.replace(env.JENKINS_URL, 'http://127.0.0.1:8080/jenkins/')
                        withEnv(["RELEASE_URL=${artifactUrl}"]) {
                            withCredentials([usernamePassword(credentialsId: 'jenkins-artifact-reader', usernameVariable: 'ARTIFACT_USER', passwordVariable: 'ARTIFACT_TOKEN')]) {
                                sh 'curl --fail --silent --show-error --user "$ARTIFACT_USER:$ARTIFACT_TOKEN" "$RELEASE_URL" -o release.json'
                            }
                        }
                    } else if (params.ENVIRONMENT != 'prod') {
                        error('DEV/TEST 必须提供后端构建归档地址')
                    }
                    def validationCommand = "python3 scripts/deploy.py --env ${params.ENVIRONMENT} validate-release --release release.json" +
                        (params.ENVIRONMENT == 'prod' ? ' --tested-release tested-release.json' : '')
                    sh validationCommand
                    sh '''python3 - <<'PY'
import json
with open('release.json', encoding='utf-8') as source:
    release = json.load(source)
print('本次镜像服务：' + ', '.join(release['images']))
PY'''
                    archiveArtifacts artifacts: 'release.json', fingerprint: true
                }
            }
        }
        stage('Approve production') {
            when { expression { params.ENVIRONMENT == 'prod' } }
            steps { input message: '请确认 TEST 当前版本已完成功能验收，批准将同一组镜像发布到 PROD。版本见本次归档 release.json。', ok: '发布' }
        }
        stage('Deploy release') {
            steps {
                script {
                    if (params.ENVIRONMENT == 'prod') {
                        // 人工确认期间 TEST 可能更新；确认后重新读取并核对，不能发布已失效的测试记录。
                        withCredentials([sshUserPrivateKey(credentialsId: 'platform-test-ssh', keyFileVariable: 'SSH_KEY', usernameVariable: 'SSH_USER')]) {
                            sh '''
                                scp -i "$SSH_KEY" -o UserKnownHostsFile=/run/platform-ci/known_hosts -o StrictHostKeyChecking=yes \
                                  "$SSH_USER@1.92.103.87:/opt/platformcloud/Platform-Deploy/.runtime/test/current.json" tested-release.json
                            '''
                        }
                        sh 'python3 scripts/deploy.py --env prod validate-release --release release.json --tested-release tested-release.json'
                    }
                }
                withCredentials([sshUserPrivateKey(credentialsId: "platform-${params.ENVIRONMENT}-ssh", keyFileVariable: 'SSH_KEY', usernameVariable: 'SSH_USER')]) {
                    sh '''
                        set -eu
                        HOST_KEY_ALIAS="$TARGET_HOST"
                        if [ "$ENVIRONMENT" = dev ]; then HOST_KEY_ALIAS=113.44.243.40; fi
                        SSH_OPTIONS="-i $SSH_KEY -o HostKeyAlias=$HOST_KEY_ALIAS -o UserKnownHostsFile=/run/platform-ci/known_hosts -o StrictHostKeyChecking=yes"
                        ssh $SSH_OPTIONS "$SSH_USER@$TARGET_HOST" "mkdir -p /opt/platformcloud/Platform-Deploy/.runtime"
                        scp $SSH_OPTIONS release.json "$SSH_USER@$TARGET_HOST:/opt/platformcloud/Platform-Deploy/.runtime/incoming.json"
                        if [ "$ENVIRONMENT" = prod ]; then
                            scp $SSH_OPTIONS tested-release.json "$SSH_USER@$TARGET_HOST:/opt/platformcloud/Platform-Deploy/.runtime/tested-release.json"
                        fi
                        ssh $SSH_OPTIONS "$SSH_USER@$TARGET_HOST" "cd /opt/platformcloud/Platform-Deploy && git fetch origin && git checkout --detach $DEPLOY_COMMIT && python3 scripts/deploy.py --env $ENVIRONMENT deploy --release .runtime/incoming.json"
                        scp $SSH_OPTIONS "$SSH_USER@$TARGET_HOST:/opt/platformcloud/Platform-Deploy/.runtime/$ENVIRONMENT/current.json" deployed-release.json
                    '''
                }
            }
        }
    }
    post { success { archiveArtifacts artifacts: 'release.json,deployed-release.json', fingerprint: true } }
}
