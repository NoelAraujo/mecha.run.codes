ARG LANG_VERSION=44
FROM fedora:${LANG_VERSION}
# fedora <3

# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

# Install language-specific dependencies
RUN dnf install -y zig make

# Load script
COPY ./zig-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD [ "/usr/bin/runcodes" ]
