FROM mecha-runcodes/compiler-images-base:latest

ARG LANG_VERSION=gfortran-14
ENV FC=${LANG_VERSION}

# Install language-specific dependencies
RUN apt-get update &&\
    apt-get install -y --no-install-recommends gcc gfortran make "${LANG_VERSION}" &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./fortran-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
