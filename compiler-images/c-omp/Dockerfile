FROM mecha-runcodes/compiler-images-base:latest

ARG COMPILER=gcc-14
ARG OMP_LIB=libgomp
ENV CC=${COMPILER}
ENV OMP_RUNTIME=${OMP_LIB}

# Install language-specific dependencies
RUN apt-get update &&\
    EXTRA="" && if [ "${OMP_LIB}" = "libomp" ]; then EXTRA="libomp-dev"; fi &&\
    apt-get install -y --no-install-recommends gcc g++ make "${COMPILER}" ${EXTRA} &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./c-omp-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
