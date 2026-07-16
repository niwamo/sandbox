FROM ubuntu:24.04

RUN apt update && apt upgrade -y; \
    apt install git vim dos2unix curl wget -y; 

RUN sed -i 's/xterm-color/xterm-color|xterm-256color/' /root/.bashrc;

COPY <<EOF /etc/wsl.conf
[network]
hostname = pydev
generateHosts = false
EOF

RUN apt install build-essential -y; \
    apt install libssl-dev zlib1g-dev libncurses5-dev \
    libncursesw5-dev libreadline-dev libsqlite3-dev libgdbm-dev \
    libdb5.3-dev libbz2-dev libexpat1-dev liblzma-dev libffi-dev -y;

RUN git clone https://github.com/python/cpython /root/cpython; \
    cd /root/cpython && ./configure --with-pydebug;

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint.sh"]
CMD ["/bin/bash"]
