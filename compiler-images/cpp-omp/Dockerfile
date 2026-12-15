FROM mecha-runcodes/compiler-images-base:latest

ARG COMPILER=g++-14
ARG OMP_LIB=libgomp
ENV CXX=${COMPILER}
ENV OMP_RUNTIME=${OMP_LIB}

# Install language-specific dependencies
RUN apt-get update &&\
    COMP_PKG="${COMPILER}" && case "${COMPILER}" in clang++*) COMP_PKG="clang${COMPILER#clang++}" ;; esac &&\
    EXTRA="" && if [ "${OMP_LIB}" = "libomp" ]; then EXTRA="libomp-dev"; fi &&\
    apt-get install -y --no-install-recommends gcc g++ make "${COMP_PKG}" ${EXTRA} &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./cpp-omp-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
