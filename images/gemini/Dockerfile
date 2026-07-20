FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV NVM_DIR=/root/.nvm

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl gnupg jq vim iputils-ping util-linux \
      python3 python3-pip python3-venv python3-requests pipx

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

USER 1000:1000

RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/deac4e0932eb3031656cdcbe12f0a7be2cacb69f/install.sh | bash && \
  export NVM_DIR="$HOME/.nvm" && \
  . "$NVM_DIR/nvm.sh" && \
  nvm install --lts && \
  nvm use --lts

RUN . "$NVM_DIR/nvm.sh" && npm install -g @google/gemini-cli

COPY bashrc /root/.bashrc

RUN unset DEBIAN_FRONTEND

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint.sh"]
CMD ["/bin/bash"]
