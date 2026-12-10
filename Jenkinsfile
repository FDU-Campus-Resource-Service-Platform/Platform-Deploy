pipeline {
    agent any
    options { disableConcurrentBuilds(); timestamps(); timeout(time: 20, unit: 'MINUTES') }
    parameters {
        string(name: 'GIT_REF', defaultValue: 'main', description: '部署配置分支或提交')
        choice(name: 'ENVIRONMENT', choices: ['dev', 'test', 'prod'], description: '目标环境')
        string(name: 'RELEASE_URL', defaultValue: '', description: '后端构建归档的 release.json URL')
    }
    stages {
        stage('Read release') {
            steps {
                script {
                    if (!params.RELEASE_URL.startsWith(env.JENKINS_URL)) { error('请选择当前 Jenkins 后端构建归档的 release.json 地址') }
                    withEnv(["RELEASE_URL=${params.RELEASE_URL}"]) {
                        withCredentials([usernamePassword(credentialsId: 'jenkins-artifact-reader', usernameVariable: 'ARTIFACT_USER', passwordVariable: 'ARTIFACT_TOKEN')]) {
                            sh 'curl --fail --silent --show-error --user "$ARTIFACT_USER:$ARTIFACT_TOKEN" "$RELEASE_URL" -o release.json'
                        }
                    }
                    def hosts = [dev: '113.44.243.40', test: '1.92.103.87', prod: '123.249.119.155']
                    env.TARGET_HOST = hosts[params.ENVIRONMENT]
                    env.DEPLOY_COMMIT = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                    env.ENVIRONMENT = params.ENVIRONMENT
                }
            }
        }
        stage('Approve production') {
            when { expression { params.ENVIRONMENT == 'prod' } }
            steps { input message: '确认将这份已在 TEST 验收的发布记录部署到 PROD？', ok: '发布' }
        }
        stage('Deploy release') {
            steps {
                withCredentials([sshUserPrivateKey(credentialsId: "platform-${params.ENVIRONMENT}-ssh", keyFileVariable: 'SSH_KEY', usernameVariable: 'SSH_USER')]) {
                    sh '''
                        set -eu
                        SSH_OPTIONS="-i $SSH_KEY -o UserKnownHostsFile=/run/platform-ci/known_hosts -o StrictHostKeyChecking=yes"
                        scp $SSH_OPTIONS release.json "$SSH_USER@$TARGET_HOST:/opt/platformcloud/Platform-Deploy/.runtime/incoming.json"
                        ssh $SSH_OPTIONS "$SSH_USER@$TARGET_HOST" "cd /opt/platformcloud/Platform-Deploy && git fetch origin && git checkout --detach $DEPLOY_COMMIT && python3 scripts/deploy.py --env $ENVIRONMENT deploy --release .runtime/incoming.json"
                    '''
                }
            }
        }
    }
    post { success { archiveArtifacts artifacts: 'release.json', fingerprint: true } }
}
