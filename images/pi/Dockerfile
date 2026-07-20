FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl gnupg jq vim iputils-ping util-linux \
      python3 python3-pip python3-venv python3-requests pipx

# pi runs on Node (it requires >= 22.19). Install Node 22 from the NodeSource apt
# repo -- set up by hand from its signing key rather than piping their setup
# script into a shell.
RUN curl -fsSL https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key \
    | gpg --dearmor -o /usr/share/keyrings/nodesource.gpg && \
  echo "deb [signed-by=/usr/share/keyrings/nodesource.gpg] https://deb.nodesource.com/node_22.x nodistro main" \
    > /etc/apt/sources.list.d/nodesource.list && \
  apt update && apt install -y nodejs

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

# The entrypoint materializes pi's OpenRouter credential from the environment on
# startup; install it as root so it is on PATH for any user.
COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint
RUN chmod 755 /usr/local/bin/sandbox-entrypoint

USER 1000:1000

COPY ./install.sh /home/ubuntu/install.sh

RUN /bin/bash /home/ubuntu/install.sh

COPY bashrc /home/ubuntu/.bashrc

RUN mkdir -p /home/ubuntu/.pi

RUN sudo chown -R ubuntu:ubuntu /home/ubuntu

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint"]
CMD ["/bin/bash"]
