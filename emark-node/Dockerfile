# eMark (DEM, MIT), aus dem Quellcode gebaut. Wir kennen keine verifizierbaren fertigen Binaries fuer arm64.
# Quelle und fester Commit stehen in emark-node/versions.env (Pflicht-Build-Argumente DEM_REPO, DEM_TAG und DEM_COMMIT; der Tag wird geladen, der Commit ist die Pruefung). Falscher Commit = Abbruch.
# Der Quellcode ist alt (Peercoin/NovaCoin-Familie, OpenSSL 1.0, Berkeley DB 5.3, Boost 1.65). Deshalb Ubuntu 18.04 (bionic) mit
# libssl1.0-dev; mit OpenSSL 1.1 kompiliert der alte Code nicht.
# Der Bau dauert lange. GitHub Actions baut jede Architektur auf einem NATIVEN Runner (kein Emulator).
# Ob der Bau gelingt, zeigt erst der Lauf "Node-Image" (noch nicht ausgefuehrt). Auf dem Raspberry Pi 5 NOCH NICHT geprueft.

FROM ubuntu:18.04 AS build
ARG DEM_REPO
ARG DEM_TAG
ARG DEM_COMMIT
ENV DEBIAN_FRONTEND=noninteractive
RUN set -eux; \
    test -n "${DEM_REPO}" && test -n "${DEM_TAG}" && test -n "${DEM_COMMIT}"; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates git build-essential libssl1.0-dev libdb5.3++-dev libdb5.3-dev \
      libboost-system-dev libboost-filesystem-dev libboost-program-options-dev libboost-thread-dev libboost-chrono-dev zlib1g-dev; \
    rm -rf /var/lib/apt/lists/*
RUN set -eux; \
    git clone --depth 1 --branch "${DEM_TAG}" "${DEM_REPO}" /src; cd /src; \
    test "$(git rev-parse HEAD)" = "${DEM_COMMIT}"
# Kein Eingriff in den Quellcode. Nur der Daemon (der auch als RPC-Client dient; es gibt keine eigene CLI). Mit Wallet, weil
# getblocktemplate den Mining-Schluessel der Wallet verlangt (die Wallet bleibt leer und ungenutzt).
# Nur arm64: Das mitgelieferte, alte LevelDB kennt aarch64 nicht ("Please implement AtomicPointer for this platform"). Ohne den
# Quellcode zu aendern, geben wir ihm eine Speicherschranke ueber die Compiler-Option (GCC-Eingebautes __sync_synchronize, vollstaendige Schranke).
# Auf amd64 bleibt alles unveraendert. Ob der Daemon auf arm64 danach laeuft, zeigt erst der CI-Lauf.
RUN set -eux; cd /src/src; \
    if [ "$(uname -m)" = "aarch64" ]; then \
      printf 'static inline void MemoryBarrier() { __sync_synchronize(); }\n' > /tmp/membarrier.h; \
      export CXXFLAGS="-include /tmp/membarrier.h -DLEVELDB_HAVE_MEMORY_BARRIER"; \
    fi; \
    make -f makefile.unix -j"$(nproc)" USE_UPNP=- eMarkd; \
    strip eMarkd; install -m 0755 eMarkd /usr/local/bin/eMarkd; \
    (ldd /usr/local/bin/eMarkd | grep -i "not found" && exit 1 || true)

FROM ubuntu:18.04
ENV DEBIAN_FRONTEND=noninteractive
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates dumb-init openssl libssl1.0.0 libdb5.3++ libboost-system1.65.1 \
      libboost-filesystem1.65.1 libboost-program-options1.65.1 libboost-thread1.65.1 libboost-chrono1.65.1 zlib1g; \
    rm -rf /var/lib/apt/lists/*
COPY --from=build /usr/local/bin/eMarkd /usr/local/bin/eMarkd
RUN (ldd /usr/local/bin/eMarkd | grep -i "not found" && exit 1 || true)

# Gleiche UID/GID in allen Containern, damit /secrets (0600) gemeinsam lesbar ist.
RUN groupadd -g 1500 dem && useradd -u 1500 -g 1500 -m dem \
    && mkdir -p /data /secrets && chown 1500:1500 /data /secrets

COPY --chmod=0755 entrypoint.sh /usr/local/bin/entrypoint.sh
COPY --chmod=0755 healthcheck.sh /usr/local/bin/healthcheck.sh

USER dem
VOLUME ["/data", "/secrets"]
# P2P 4555 (Mainnet). RPC 4444 wird NIE veroeffentlicht.
EXPOSE 4555
HEALTHCHECK --interval=60s --timeout=20s --start-period=600s --retries=5 CMD ["/usr/local/bin/healthcheck.sh"]
ENTRYPOINT ["/usr/bin/dumb-init", "--", "/usr/local/bin/entrypoint.sh"]
