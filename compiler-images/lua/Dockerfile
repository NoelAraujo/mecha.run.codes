FROM mecha-runcodes/compiler-images-base:latest

ARG LANG_VERSION=lua5.4

# Install language-specific dependencies
RUN apt-get update &&\
    apt-get install -y --no-install-recommends "${LANG_VERSION}" luarocks &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./lua-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
