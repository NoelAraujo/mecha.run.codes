ARG LANG_VERSION=3.14
FROM python:${LANG_VERSION}-slim-trixie
# Load base executables
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/monitor /usr/bin/monitor
COPY --from=mecha-runcodes/compiler-images-base:latest /usr/bin/runcodes /usr/bin/runcodes

# System Upgrade
RUN apt-get update -y &&\
    apt-get install -y make &&\
    apt-get clean &&\
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir numpy scipy imageio nltk scikit-image matplotlib pyscipopt pymcdc coverage

# Load script
COPY ./python-script.sh /tmp/script.sh

RUN cat /tmp/script.sh >> /usr/bin/runcodes &&\
    rm /tmp/script.sh

WORKDIR /root

CMD ["/usr/bin/runcodes"]
