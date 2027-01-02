FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates build-essential ninja-build cmake pkg-config libdbus-1-dev libavahi-client-dev avahi-daemon dbus libreadline-dev iproute2 iputils-ping tcpdump procps && rm -rf /var/lib/apt/lists/*
# Supply the pinned recursive checkout in src/ from the host.
COPY src/ /src/
RUN cmake -S /src/third_party/openthread/repo -B /sim -GNinja -DOT_PLATFORM=simulation -DOT_TCP=OFF -DOT_SRP_CLIENT=ON -DOT_ECDSA=ON -DOT_MAC_FILTER=ON -DBUILD_TESTING=OFF \
    && cmake --build /sim --parallel 3 --target ot-rcp ot-cli-mtd ot-cli-ftd
RUN cmake -S /src -B /br -GNinja -DBUILD_TESTING=OFF -DOTBR_WEB=OFF -DOTBR_REST=OFF -DOTBR_DBUS=OFF -DOTBR_MDNS=openthread -DOT_FIREWALL=OFF -DOTBR_TREL=OFF -DOTBR_NAT64=OFF -DOTBR_DNS_UPSTREAM_QUERY=OFF \
    && cmake --build /br --parallel 3 --target otbr-agent ot-ctl
