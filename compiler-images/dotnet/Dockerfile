ARG LANG_VERSION=10.0
FROM mcr.microsoft.com/dotnet/sdk:${LANG_VERSION}-noble

# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

# System Upgrade
RUN apt-get update -y &&\
    apt-get install -y make &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

# Load script
COPY ./dotnet-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
