FROM mecha-runcodes/compiler-images-base:latest

ARG LANG_VERSION=g++-14
ENV CXX=${LANG_VERSION}

# Install language-specific dependencies
RUN apt-get update &&\
    COMP_PKG="${LANG_VERSION}" && case "${LANG_VERSION}" in clang++*) COMP_PKG="clang${LANG_VERSION#clang++}" ;; esac &&\
    apt-get install -y --no-install-recommends gcc g++ make cmake libgtest-dev openmpi-bin libopenmpi-dev "${COMP_PKG}" &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./cpp-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
