FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV NVM_DIR=/root/.nvm

RUN apt update && apt install -y curl gnupg

RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/deac4e0932eb3031656cdcbe12f0a7be2cacb69f/install.sh | bash && \
  export NVM_DIR="$HOME/.nvm" && \
  . "$NVM_DIR/nvm.sh" && \
  nvm install --lts && \
  nvm use --lts

RUN . "$NVM_DIR/nvm.sh" && npm install -g @google/gemini-cli

COPY bashrc /root/.bashrc

RUN unset DEBIAN_FRONTEND

CMD ["/bin/bash"]
