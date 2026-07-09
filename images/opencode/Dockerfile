FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl jq vim python3 iputils-ping ca-certificates

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

# The entrypoint materializes opencode's OpenRouter credential from the
# environment on startup; install it as root so it is on PATH for any user.
COPY entrypoint.sh /usr/local/bin/opencode-entrypoint
RUN chmod 755 /usr/local/bin/opencode-entrypoint

USER 1000:1000

COPY ./install.sh /home/ubuntu/install.sh

RUN /bin/bash /home/ubuntu/install.sh

COPY bashrc /home/ubuntu/.bashrc

# Pre-create mount targets so Docker doesn't create intermediate dirs as root
RUN mkdir -p /home/ubuntu/.local/share/opencode /home/ubuntu/.config/opencode

RUN sudo chown -R ubuntu:ubuntu /home/ubuntu

ENTRYPOINT ["/usr/local/bin/opencode-entrypoint"]

CMD ["/bin/bash"]
