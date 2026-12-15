FROM mecha-runcodes/compiler-images-base:latest

ARG COMPILER=gcc-14
ARG OMP_LIB=libgomp
ARG MPI_IMPL=openmpi
ENV MPI_IMPL=${MPI_IMPL}
ENV OMP_RUNTIME=${OMP_LIB}
ENV OMPI_CC=${COMPILER}
ENV MPICH_CC=${COMPILER}

# Install language-specific dependencies
RUN apt-get update &&\
    EXTRA="" && if [ "${OMP_LIB}" = "libomp" ]; then EXTRA="libomp-dev"; fi &&\
    if [ "${MPI_IMPL}" = "mpich" ]; then MPI_PKGS="mpich libmpich-dev"; else MPI_PKGS="openmpi-bin libopenmpi-dev"; fi &&\
    apt-get install -y --no-install-recommends gcc g++ make ${MPI_PKGS} "${COMPILER}" ${EXTRA} &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./c-omp-mpi-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
