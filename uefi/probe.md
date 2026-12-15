# Probe: can this machine build the opd2511 UEFI firmware?

Measured 2026-12-15 on this host. Every result below is something that was run and
observed; anything not observed is listed under "Not attempted". Verbatim errors
are quoted, not paraphrased, because "engine not ready" and "engine broken" lead to
different next steps.

Hygiene note: the only machine-specific strings in this file are software install
locations (`D:\Docker\`), because they are the diagnostic — "the daemon is not
where you think it is" was half of the problem. No user directories, no serials,
no tokens.

The rest of the detail is in `uefi/README.md` (what the package must contain) and
`uefi/Dockerfile` (the toolchain).

Short answer: **the engine runs and the registry works; the internet is the
blocker.** HTTPS from inside a container fails certificate verification, host
fetches are slow enough that the full Mu-Silicium tree is a multi-hour download,
and a firmware build needs that tree plus its submodules. What *does* work is
`api.github.com`, `github.com`, `codeload.github.com` (slowly), and the Ubuntu/HTTP
Debian paths.

## 1. Docker engine

| Step | Result |
| --- | --- |
| `docker version` | client 29.9.2; daemon **down** |
| daemon error | see below |
| `wsl -l -v` | `docker-desktop` **Stopped** |
| `Get-Service com.docker.service` | `Stopped`, `Manual` |
| `Start-Service com.docker.service` | failed, not elevated |
| after `Start-Process "D:\Docker\Docker Desktop.exe"` | `docker info` → `ServerVersion 29.9.2` |

Verbatim daemon error, seen repeatedly:

```
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine;
check if the path is correct and if the daemon is running:
open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified.
```

Starting the service directly is not available to this account:

```
Start-Service com.docker.service
  Start-Service : 由于以下错误无法启动服务 'Docker Desktop Service (com.docker.service)':
  Cannot open 'com.docker.service' service on computer '.'.
```

The GUI path is the one that works, and the executable is **not** under
`C:\Program Files` on this machine: it is `Docker Desktop.exe` under a `D:\Docker\`
install (`D:\Docker\resources\bin\docker.exe` is the CLI). Worth checking before
concluding the daemon is broken: on a default install you would look in the wrong
place, find nothing, and blame the engine.

**The engine flaps.** It answered at 16:22, was gone again at 16:23 with the same
`npipe` error, came back when relaunched, and went down a second time between
command windows. It stays up reliably while a long-lived process keeps relaunching
it, which is what the build attempts below ran under. Treat any single `docker`
failure as "check `docker info` first", not as "Docker is broken": the CLI and the
daemon are separate failures here and look identical in a shell transcript.

## 2. Registry and images

There was already a cache of images pulled through Chinese registry mirrors
(`docker.m.daocloud.io`, `docker.1ms.run`, `dockerproxy.net`) plus
`hello-world:latest` and `surrealdb/surrealdb:v2`.

| Action | Result |
| --- | --- |
| `docker run --rm hello-world` | `Hello from Docker!`, exit 0 — daemon runs containers |
| `docker pull debian:bookworm-slim` (docker.io) | **72.1 s**, digest `sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e`, 113552730 bytes |
| `docker pull docker.m.daocloud.io/library/debian:bookworm-slim` | **106.3 s**, `sha256:e67eeead…ce0e` — byte-identical digest |

The daemon has four Chinese mirrors configured, and it names them itself:

```
$ docker info --format '{{json .RegistryConfig.Mirrors}}'
["https://docker.1ms.run/","https://docker.m.daocloud.io/","https://dockerproxy.net/","https://docker.xuanyuan.me/"]
$ docker info --format 'driver={{.Driver}} os={{.OperatingSystem}}'
driver=overlayfs os=Docker Desktop
```

So `docker.io` itself is reachable from here and the mirror is not needed for the
base image; it is a fallback that yields the same content, which is why the
Dockerfile pins the digest and leaves the mirror to the caller.

@@UBUNTU_PULL@@

One dead end worth recording: the `# syntax=docker/dockerfile:1` directive makes
BuildKit fetch a 15.19 MB frontend image from `docker.io` before the first
instruction runs. That download ran at roughly 80 KB/s and died:

```
#3 sha256:03f648a05b5780c2a0e4b43c93eb1838c6b9b32131b25f4199f42a788d106315 11.53MB / 15.19MB 127.8s
ERROR: failed to build: failed to solve: Unavailable: error reading from server: EOF
```

The Dockerfile therefore carries no `syntax` directive; nothing in it needs a
frontend newer than the built-in one.

## 3. Network from the host, through `node`

`git clone`, `curl` and `winget` are not usable on this host (TLS interception:
`schannel: the revocation status is unknown`). Node's `fetch` is, so every result
below comes from a small `.mjs` that reads the first 64 KiB of the response.

| Target | Result |
| --- | --- |
| DNS for all 8 probed hosts | resolve (no DNS problem anywhere) |
| `api.github.com` (repo metadata) | **200**, JSON |
| `github.com` (HTML) | **200** |
| `codeload.github.com` (tarball) | **200**, `application/x-gzip`, bytes flow |
| `raw.githubusercontent.com` | **ETIMEDOUT** |
| `mirrors.tuna.tsinghua.edu.cn/` (root) | **ETIMEDOUT** |
| `mirrors.tuna.tsinghua.edu.cn/github-release/` | **200**, 21 KB |
| `mirrors.tuna.tsinghua.edu.cn/debian/dists/stable/Release` | **200**, 138611 bytes |

Note the TUNA split: the mirror root times out while two paths under it answer.
That is a routing/proxy artifact, not a dead mirror, and it means "TUNA works" is
only true for specific paths.

Verbatim failure shape for the two timeouts:

```
FAILED name=TypeError message="fetch failed" | cause: ETIMEDOUT
```

Through `api.github.com` (which works) the relevant upstream facts could still be
read, which is how `uefi/README.md` was written without guessing:
`Project-Silicium/Mu-Silicium` at
`08427148f2f344615b0106922aefdfaea6f1269c`, its `Platforms/` list (no `Oppo`), a
real `Pkg` layout, and `UniXNU/UniXNU`'s `docs/porting/uefi-firmware.md`.

## 4. Source download: measured throughput

`codeload.github.com` serves the tarball, but slowly. Two measurements, both cut
short by a budget rather than by a protocol error — the bytes flow, the rate does
not allow a session-sized download:

| Target | Budget | Bytes received | Rate |
| --- | --- | --- | --- |
| `UniXNU/UniXNU` tarball | 120 s | **2,103,549** (2.01 MiB) | ~17.5 KB/s |
| `Project-Silicium/Mu-Silicium` tarball | 300 s | **2,165,531** (2.07 MiB) | ~15 KB/s (15,051 B/s over a 10 s window near the end) |

Repository sizes from the GitHub API: `UniXNU/UniXNU` 19690 KB, `Mu-Silicium`
135953 KB. At this rate the UniXNU tree is ~15 minutes and the firmware tree alone
is roughly **2.5 hours**, before its submodules (`Common/Mu`, `Mu_Basecore`,
`Binaries`, OpenSSL …). That is why this probe did not assemble the tree: a
download that cannot finish inside a working session is not a build input, it is a
background job.

Exact failure mode when the budget runs out, for the record:

```
status=200 OK type=application/x-gzip len=null
FAILED after 2103549 bytes (120.0s): AbortError "This operation was aborted"
```

## 5. Network from inside a container

This is the finding that decides the Dockerfile's shape.

HTTPS to the mirror **fails certificate verification** inside the container:

```
Err:1 https://mirrors.tuna.tsinghua.edu.cn/debian bookworm InRelease
  Certificate verification failed: The certificate is NOT trusted. The certificate
  issuer is unknown.  Could not handshake: Error in the certificate verification.
  [IP: 101.6.15.130 443]
```

Plain HTTP is not blocked the same way — the same run fetched
`http://deb.debian.org/debian-security bookworm-security InRelease` (34.8 kB) and
`bookworm-updates` (55.4 kB) — but a bare `apt-get update` over the default
sources did **not** complete in seven minutes and was killed, so "HTTP works" is
true for individual files and unproven for a full package index.

Consequence for the Dockerfile: it stays on `http://deb.debian.org` (the base
image's own default) and exposes `APT_MIRROR` as a build argument rather than
switching to an HTTPS mirror it cannot verify. Installing a TLS-intercepting CA
into the image to make HTTPS work would be papering over the host's proxy, not
fixing the build, and is deliberately not done.

## 6. Build attempt

`uefi/Dockerfile` builds a toolchain (EDK II / CLANGPDB prerequisites), not
firmware. It pins `debian:bookworm-slim` by the digest measured in §2, symlinks
`clang`, `lld-link`, `llvm-lib`, `llvm-rc` into `CLANG_BIN` (EDK II looks for those
exact names), and fails loudly if any is missing.

<!-- BUILD-RESULT -->

## Not attempted, and why

- **A firmware build.** No Mu-Silicium tree on disk (§4), no `opd2511Pkg` exists
  (upstream has no `Platforms/Oppo`), and EDK II needs the submodules as well. A
  build started now could not finish, so none was started.
- **Fetching Mu-Silicium through the mirror.** `github-release` on TUNA mirrors
  release assets for selected projects; Mu-Silicium is not among them, and its
  tarball is not a release asset.
- **Making HTTPS work inside the container** by trusting a local CA. That would
  hide a host-level interception problem inside the image and is out of scope.

## 7. What this means for the port

The firmware work is not blocked by the Dockerfile — it is blocked by ~136 MB of
source at ~15 KB/s. The realistic paths, in order:

1. Fetch the tree on a host with working HTTPS (or through a proxy that does not
   break certificates), then `docker build -f uefi/Dockerfile` here and mount the
   tree into the container. The image only needs to compile what is already on
   disk.
2. If the only route stays `node`, run the download as a background job with a
   resume/retry loop and accept hours; check the tarball's SHA-256 against the
   commit before using it.
3. Until then `opd2511Pkg` cannot be validated at all, which is why
   `uefi/README.md` describes what must exist rather than claiming a result.

## 8. Reproducing this probe

```sh
docker info --format '{{.ServerVersion}}'
docker run --rm hello-world
node probe-net.mjs            # host fetch matrix, first 64 KiB per target
node get-src.mjs <url> <out>  # timed stream to disk, prints sha256
docker run --rm debian:bookworm-slim sh -c 'apt-get update'
docker build -t unixnu-uefi-toolchain .   # from uefi/, no --build-arg needed
```

The two `.mjs` helpers were scratch tools for this probe and are not committed;
their behaviour is described above so they can be rewritten in a minute.
