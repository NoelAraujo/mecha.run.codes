FROM mecha-runcodes/compiler-images-base:latest

ARG LANG_VERSION=gcc-14
ENV CC=${LANG_VERSION}

# Install language-specific dependencies
RUN apt-get update &&\
    apt-get install -y --no-install-recommends gcc g++ make openmpi-bin libopenmpi-dev "${LANG_VERSION}" &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./c-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD [ "/usr/bin/runcodes" ]
