FROM golang:1.21.4-bookworm

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y; \
    apt install git vim dos2unix curl wget iproute2 iputils-ping gnupg software-properties-common netcat-traditional lsof procps iptables strace -y; \
    wget -O- https://apt.releases.hashicorp.com/gpg | gpg --dearmor | \
        tee /usr/share/keyrings/hashicorp-archive-keyring.gpg; \
    echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" | \
        tee /etc/apt/sources.list.d/hashicorp.list; \
    apt update && apt install packer terraform -y; 

COPY entrypoint.sh /usr/local/bin/sandbox-entrypoint.sh
RUN chmod +x /usr/local/bin/sandbox-entrypoint.sh

USER 1000:1000

COPY bashrc /root/.bashrc

RUN unset DEBIAN_FRONTEND

ENTRYPOINT ["/usr/local/bin/sandbox-entrypoint.sh"]
CMD ["/bin/bash"]
