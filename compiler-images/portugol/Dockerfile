FROM eclipse-temurin:25-jdk-noble

# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

RUN mkdir /bin/portugol

COPY portugol /bin/portugol

# Load script
COPY ./portugol-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
