ARG JAVA_IMAGE=eclipse-temurin:25-jdk-noble
FROM ${JAVA_IMAGE}

# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

# Install make on both Debian/Ubuntu (Temurin, Semeru) and RHEL/Oracle (Corretto, GraalVM)
RUN if command -v apt-get >/dev/null 2>&1; then \
        apt-get update -y && apt-get install -y --no-install-recommends make && apt-get clean && rm -rf /var/lib/apt/lists/*; \
    elif command -v microdnf >/dev/null 2>&1; then \
        microdnf install -y make && microdnf clean all; \
    elif command -v dnf >/dev/null 2>&1; then \
        dnf install -y make && dnf clean all; \
    fi

# Load script
COPY ./java-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
