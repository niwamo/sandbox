FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl gnupg jq vim iputils-ping util-linux \
      python3 python3-pip python3-venv python3-requests pipx

COPY ./install.sh /opt/install.sh

RUN /bin/bash /opt/install.sh

RUN chmod -x /etc/update-motd.d/* \
  echo 'Example:' >> /etc/motd; \
  echo 'codeql database create ./.codeql --language=python' >> /etc/motd; \
  echo 'ls /opt/codeql/qlpacks/codeql/python-queries/*/codeql-suites/' >> /etc/motd; \
  echo 'codeql database analyze ./.codeql python-security-and-quality.qls --format=csv --output /tmp/results.csv' >> /etc/motd;

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

USER 1000:1000

COPY bashrc /home/ubuntu/.bashrc

RUN unset DEBIAN_FRONTEND

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint.sh"]
CMD ["/bin/bash"]
