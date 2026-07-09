FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt update && apt upgrade -y && \
  apt install -y sudo git curl jq vim python3 iputils-ping ca-certificates unzip

RUN usermod -aG sudo ubuntu; \
  echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers.d/ubuntu

USER 1000:1000

COPY ./install.sh /home/ubuntu/install.sh

RUN /bin/bash /home/ubuntu/install.sh

COPY bashrc /home/ubuntu/.bashrc

RUN sudo chown -R ubuntu:ubuntu /home/ubuntu

CMD ["/bin/bash"]
