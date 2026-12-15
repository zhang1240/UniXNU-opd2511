# syntax=docker/dockerfile:1
#
# EDK II / Mu-Silicium toolchain for the opd2511 UniXNU UEFI port.
#
# Deliberately no `# syntax=docker/dockerfile:1` line: that directive makes
# BuildKit fetch a 15.19 MB frontend image from docker.io on every build, and on
# this host it died at 11.53/15.19 MB with "error reading from server: EOF"
# (probe.md). Nothing here needs a newer frontend than the built-in one.
#
# Purpose: give `unixnu build firmware` the toolchain EDK II needs for
# AARCH64 + CLANGPDB — clang, lld-link, llvm-lib, llvm-rc reachable through
# CLANG_BIN under exactly those names, plus the BaseTools prerequisites
# (python3, make, gcc, uuid-dev) and git for the Mu-Silicium submodules.
#
# This image does NOT contain Mu-Silicium. Sources are fetched on the host and
# mounted, because the build host's network is the fragile part (see probe.md):
# the tree is too large to bake in and too slow to download inside a build.
#
# Verify (what probe.md records):
#   docker build -t unixnu-uefi-toolchain .
#   docker run --rm unixnu-uefi-toolchain sh -lc 'echo $CLANG_BIN; ls $CLANG_BIN'
#
# No build result is claimed by this file. It builds a toolchain, not firmware.

# Pinned by digest, measured on this host with `docker image inspect`
# (debian:bookworm-slim, 2026-12-15). A tag alone would float.
FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e

# The official mirror stalled on this host (probe.md); the TUNA mirror answered.
# Default stays official so the image is meaningful off this machine; pass
# --build-arg APT_MIRROR=mirrors.tuna.tsinghua.edu.cn here.
ARG APT_MIRROR=deb.debian.org

ENV DEBIAN_FRONTEND=noninteractive \
    CLANG_BIN=/opt/clang-bin \
    WORKSPACE=/work \
    LC_ALL=C.UTF-8

RUN set -eux; \
    if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi; \
    if [ -f /etc/apt/sources.list ]; then \
      sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list; \
    fi; \
    apt-get -o Acquire::https::Timeout=30 -o Acquire::Retries=3 update; \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        git \
        make \
        gcc \
        python3 \
        python3-venv \
        uuid-dev \
        clang-16 \
        lld-16 \
        llvm-16 \
        llvm-16-tools \
        file \
        xz-utils \
        cpio \
        dosfstools \
        mtools \
        fdisk \
    ; \
    rm -rf /var/lib/apt/lists/*

# EDK II's CLANGPDB path looks for these names, not the versioned Debian ones.
# llvm-rc lives in llvm-16-tools on bookworm; llvm-lib and lld-link in llvm-16 /
# lld-16. If any is missing the build fails here rather than halfway through.
RUN set -eux; \
    mkdir -p "$CLANG_BIN"; \
    ln -sf /usr/bin/clang-16            "$CLANG_BIN/clang"; \
    ln -sf /usr/bin/clang++-16          "$CLANG_BIN/clang++"; \
    ln -sf /usr/bin/lld-link-16         "$CLANG_BIN/lld-link"; \
    ln -sf /usr/bin/llvm-lib-16         "$CLANG_BIN/llvm-lib"; \
    ln -sf /usr/bin/llvm-rc-16          "$CLANG_BIN/llvm-rc"; \
    ln -sf /usr/bin/llvm-objcopy-16     "$CLANG_BIN/llvm-objcopy"; \
    ln -sf /usr/bin/llvm-objdump-16     "$CLANG_BIN/llvm-objdump"; \
    for t in clang lld-link llvm-lib llvm-rc llvm-objcopy; do \
      test -x "$CLANG_BIN/$t" || { echo "missing $t"; exit 1; }; \
    done

# Reported into the build log; also the thing to quote if a firmware build
# misbehaves, since mismatched Clang and LLD releases are a documented failure
# mode for CLANGPDB.
RUN set -eux; \
    "$CLANG_BIN/clang" --version | head -1; \
    "$CLANG_BIN/lld-link" --version | head -1; \
    "$CLANG_BIN/llvm-lib" --version | head -1; \
    python3 --version; \
    make --version | head -1

WORKDIR /work

# Typical use on this host (sources under /src, results under /out):
#   docker run --rm -v "$PWD/../Mu-Silicium:/src" -v "$PWD/out:/out" \
#     unixnu-uefi-toolchain bash -lc \
#     'cd /src && python3 BaseTools/Source/C/bin/../Python/Edk2ToolsBuild.py'
#
# The UniXNU driver builds BaseTools itself when GenFw is absent; this image
# only guarantees the prerequisites are present.
CMD ["bash"]
