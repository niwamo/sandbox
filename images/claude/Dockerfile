FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl jq vim python3 iputils-ping util-linux

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

USER 1000:1000

COPY ./install.sh /home/ubuntu/install.sh

RUN /bin/bash /home/ubuntu/install.sh

RUN mkdir -p /home/ubuntu/.claude

COPY bashrc /home/ubuntu/.bashrc

RUN unset DEBIAN_FRONTEND

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint.sh"]
CMD ["/bin/bash"]
