ARG LANG_VERSION=slim
FROM rust:${LANG_VERSION}

# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

# System Upgrade. `rustc` invokes `cc` to link, and rust:slim does not ship it.
RUN apt-get update -y &&\
    apt-get install -y make gcc libc6-dev &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./rust-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
