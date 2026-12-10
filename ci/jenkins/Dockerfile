FROM docker.m.daocloud.io/library/docker:29-cli AS docker-cli
FROM docker.m.daocloud.io/jenkins/jenkins:2.541.3-jdk21
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 openssh-client curl git ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/ /usr/local/libexec/docker/cli-plugins/
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
USER jenkins
