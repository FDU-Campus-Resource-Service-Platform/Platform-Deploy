FROM docker.m.daocloud.io/library/docker:29-cli AS docker-cli
FROM docker.m.daocloud.io/jenkins/jenkins:2.580.3-jdk21
USER root
ENV JENKINS_UC_DOWNLOAD=https://mirrors.tuna.tsinghua.edu.cn/jenkins/plugins
RUN sed -i 's|http://deb.debian.org|https://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 update && \
    apt-get -o Acquire::Retries=2 -o Acquire::https::Timeout=30 install -y --no-install-recommends python3 && \
    rm -rf /var/lib/apt/lists/*
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/ /usr/local/libexec/docker/cli-plugins/
COPY plugins.lock.yaml /usr/share/jenkins/ref/plugins.lock.yaml
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.lock.yaml --latest false
USER jenkins
