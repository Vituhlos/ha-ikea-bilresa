FROM ghcr.io/matter-js/matterjs-server@sha256:5591f9f65926ca4b13b34cfd9c9888cb9d9ee9f147fe0b04c8e025cbeeee0eb7 AS matter
FROM bilresa-stage5-otbr:21e93b2
RUN cmake -S /src/third_party/openthread/repo -B /peer -GNinja -DOT_PLATFORM=posix -DOT_DAEMON=ON -DOT_SRP_CLIENT=ON -DOT_ECDSA=ON -DBUILD_TESTING=OFF \
    && cmake --build /peer --parallel 4 --target ot-daemon ot-ctl
COPY --from=matter /usr/local/bin/node /usr/local/bin/node
COPY --from=matter /app/node_modules /app/node_modules
