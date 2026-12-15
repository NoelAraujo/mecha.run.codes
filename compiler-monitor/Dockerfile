# Compilation image
FROM debian:trixie-slim AS builder

# Install build tools
RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential cmake libboost-all-dev pkg-config ninja-build && \
    rm -rf /var/lib/apt/lists/*

# Create build directory
RUN mkdir /build
WORKDIR /build
COPY ./CMakeLists.txt ./CMakeLists.txt
COPY ./src/ ./src/

# Build project
RUN cmake .
RUN cmake --build .

# Create final image with only the built binary
FROM debian:trixie-slim AS dist
COPY --from=builder /build/monitor /usr/bin/monitor
