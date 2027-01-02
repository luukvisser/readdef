# The tools that size.py, speed.py and multi.py compare. run.py gives their versions, from ../versions.toml.
ARG NODE
FROM node:${NODE}-trixie-slim AS node
FROM python:3.14-slim-trixie
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends ripgrep curl ca-certificates nodejs npm >/dev/null \
 && rm -rf /var/lib/apt/lists/*
ARG AST_OUTLINE AST_GREP
RUN pip install -q --no-cache-dir --only-binary=:all: "ast-outline==$AST_OUTLINE" "ast-grep-cli==$AST_GREP"
ARG PROBE PROBE_SHA256
RUN curl -fsSL -o /tmp/probe.tar.gz "https://github.com/probelabs/probe/releases/download/v$PROBE/probe-v$PROBE-x86_64-unknown-linux-musl.tar.gz" \
 && echo "$PROBE_SHA256  /tmp/probe.tar.gz" | sha256sum -c - \
 && mkdir /tmp/probe && tar -xzf /tmp/probe.tar.gz -C /tmp/probe \
 && install "$(find /tmp/probe -type f -name 'probe*' -size +5M)" /usr/local/bin/probe \
 && rm -rf /tmp/probe /tmp/probe.tar.gz
ARG TILTH
RUN npm install -g -q "tilth@$TILTH" && ln -s "$(command -v tilth)" /usr/local/bin/tilth-bin && npm cache clean --force

# Serena reports each start to its makers unless told not to: off, also while the image is built.
ENV SERENA_USAGE_REPORTING=false
# Serena, in its own venv, and uv, with which it installs and starts Pyright.
ARG SERENA UV
RUN python3 -m venv /opt/serena && /opt/serena/bin/pip install -q --no-cache-dir "serena-agent==$SERENA" "uv==$UV"
# Go for gopls.
ARG GO GO_SHA256
RUN curl -fsSL -o /tmp/go.tar.gz "https://go.dev/dl/go$GO.linux-amd64.tar.gz" \
 && echo "$GO_SHA256  /tmp/go.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/go.tar.gz -C /opt && rm /tmp/go.tar.gz
# The `serena` command: Serena gets its own home, with its language servers and their caches, and a PATH that the
# other tools do not see.
RUN printf '%s\n' '#!/bin/sh' \
    'export HOME=/opt/serena-home GOTOOLCHAIN=local' \
    'export PATH="$HOME/go/bin:$HOME/.cargo/bin:/opt/go/bin:$PATH:/opt/serena/bin"' \
    'exec /opt/serena/bin/serena "$@"' > /usr/local/bin/serena \
 && chmod +x /usr/local/bin/serena && mkdir /opt/serena-home
# gopls, and rust-analyzer with its toolchain.
ARG GOPLS RUSTUP RUSTUP_SHA256 RUST
RUN export HOME=/opt/serena-home GOTOOLCHAIN=local \
 && /opt/go/bin/go install golang.org/x/tools/gopls@v"$GOPLS" && /opt/go/bin/go clean -cache -modcache \
 && curl -fsSL -o /tmp/rustup-init "https://static.rust-lang.org/rustup/archive/$RUSTUP/x86_64-unknown-linux-gnu/rustup-init" \
 && echo "$RUSTUP_SHA256  /tmp/rustup-init" | sha256sum -c - \
 && chmod +x /tmp/rustup-init \
 && /tmp/rustup-init -y -q --no-modify-path --profile minimal --default-toolchain "$RUST" -c rust-analyzer \
 && rm /tmp/rustup-init
# Serena's default configuration, except that its per-project data goes outside the project, which is read-only. It
# downloads the other language servers itself, at the versions it pins, when each is first used: here, on one small
# project per language. The containers run as any user, so its home is writable for all. Serena also sets the mode of the
# Java and clangd binaries at every start, which only their owner may do: run.py passes the uid that measures.
ARG RUN_UID=1000
COPY serena_mcp.py /opt/serena-bench/
RUN HOME=/opt/serena-home /opt/serena/bin/serena init >/dev/null \
 && sed -i 's|^project_serena_folder_location: .*|project_serena_folder_location: "/tmp/serena-projects/$projectFolderName/.serena"|' \
    /opt/serena-home/.serena/serena_config.yml \
 && grep -q '^project_serena_folder_location: "/tmp/' /opt/serena-home/.serena/serena_config.yml \
 && python3 -B /opt/serena-bench/serena_mcp.py \
 && rm -rf /tmp/warm /tmp/serena-projects /opt/serena-home/.npm \
 && chmod -R a+rwX /opt/serena-home \
 && cd /opt/serena-home/.serena/language_servers/static \
 && chown "$RUN_UID" EclipseJDTLS/*/extension/jre/*/bin/java ClangdLanguageServer/clangd/*/bin/clangd
# octocode, pitlane and cona. octocode needs a newer Node than Debian's: it gets its own, which tilth does not see.
ARG OCTOCODE PITLANE PITLANE_SHA256 PITLANE_GUIDE_SHA256 CONA CONA_SHA256
COPY --from=node /usr/local/bin/node /opt/octocode/bin/node
RUN npm install -g -q --prefix /opt/octocode "@octocodeai/octocode-mcp@$OCTOCODE" && npm cache clean --force \
 && printf '%s\n' '#!/bin/sh' 'PATH="/opt/octocode/bin:$PATH" exec /opt/octocode/bin/octocode-mcp "$@"' \
    > /usr/local/bin/octocode-mcp \
 && chmod +x /usr/local/bin/octocode-mcp
RUN curl -fsSL -o /tmp/pitlane.tar.gz "https://github.com/eresende/pitlane-mcp/releases/download/v$PITLANE/pitlane-mcp-linux-x86_64.tar.gz" \
 && echo "$PITLANE_SHA256  /tmp/pitlane.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/pitlane.tar.gz -C /usr/local/bin --no-same-owner pitlane pitlane-mcp \
 && curl -fsSL -o /opt/pitlane-agent-guidance.md "https://raw.githubusercontent.com/eresende/pitlane-mcp/v$PITLANE/docs/agent-guidance.md" \
 && echo "$PITLANE_GUIDE_SHA256  /opt/pitlane-agent-guidance.md" | sha256sum -c - \
 && curl -fsSL -o /tmp/cona.tar.gz "https://github.com/ph1p/cona/releases/download/v$CONA/cona-v$CONA-x86_64-unknown-linux-gnu.tar.gz" \
 && echo "$CONA_SHA256  /tmp/cona.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/cona.tar.gz -C /usr/local/bin --no-same-owner ./cona ./cona-resolve-helper \
 && rm /tmp/pitlane.tar.gz /tmp/cona.tar.gz
# sem counts its commands and looks for updates unless told not to.
ENV SEM_NO_TELEMETRY=1 DO_NOT_TRACK=1
ARG SEM SEM_SHA256
RUN curl -fsSL -o /tmp/sem.tar.gz "https://github.com/Ataraxy-Labs/sem/releases/download/v$SEM/sem-linux-x86_64.tar.gz" \
 && echo "$SEM_SHA256  /tmp/sem.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/sem.tar.gz -C /usr/local/bin --no-same-owner sem \
 && rm /tmp/sem.tar.gz
RUN useradd -m u
USER u
