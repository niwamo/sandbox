FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl gnupg jq vim iputils-ping util-linux \
      python3 python3-pip python3-venv python3-requests pipx

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

USER 1000:1000

COPY ./install.sh /home/ubuntu/install.sh

RUN /bin/bash /home/ubuntu/install.sh

COPY bashrc /home/ubuntu/.bashrc

# Pre-create mount targets so Docker doesn't create intermediate dirs as root
RUN mkdir -p /home/ubuntu/.local/share/opencode /home/ubuntu/.config/opencode

RUN sudo chown -R ubuntu:ubuntu /home/ubuntu

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint"]

CMD ["/bin/bash"]
