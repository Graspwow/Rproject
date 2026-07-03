FROM ubuntu:22.04 AS base
USER root
SHELL ["/bin/bash", "-c"]

ARG NEED_MIRROR=0
ARG LIGHTEN=0
ENV LIGHTEN=${LIGHTEN}

WORKDIR /chainlink

# 复制通过download_deps.py下载的模型
RUN mkdir -p /chainlink/rag/res/deepdoc /root/.chainlink

ENV TIKA_SERVER_JAR="file:///chainlink/tika-server-standard-3.0.0.jar"
ENV DEBIAN_FRONTEND=noninteractive

RUN --mount=type=cache,id=ragflow_apt,target=/var/cache/apt,sharing=locked \
    if [ "$NEED_MIRROR" == "1" ]; then \
        sed -i 's|http://archive.ubuntu.com|https://mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list; \
    fi; \
    rm -f /etc/apt/apt.conf.d/docker-clean && \
    echo 'Binary::apt::APT::Keep-Downloaded-Packages "true";' > /etc/apt/apt.conf.d/keep-cache && \
    chmod 1777 /tmp && \
    apt update && \
    apt --no-install-recommends install -y ca-certificates && \
    apt update && \
    apt install -y libglib2.0-0 libglx-mesa0 libgl1 && \
    apt install -y pkg-config libicu-dev libgdiplus && \
    apt install -y default-jdk && \
    apt install -y libatk-bridge2.0-0 && \
    apt install -y libpython3-dev libgtk-4-1 libnss3 xdg-utils libgbm-dev && \
    apt install -y libjemalloc-dev netcat-traditional && \
	apt update && \
    apt install -y python3-pip pipx nginx unzip curl wget git vim less

RUN if [ "$NEED_MIRROR" == "1" ]; then \
		pip3 config set global.index-url https://mirrors.aliyun.com/pypi/simple && \
		pip3 config set global.trusted-host mirrors.aliyun.com; \
		mkdir -p /etc/uv && \
        echo "[[index]]" > /etc/uv/uv.toml && \
        echo 'url = "https://mirrors.aliyun.com/pypi/simple"' >> /etc/uv/uv.toml && \
        echo "default = true" >> /etc/uv/uv.toml; \
	fi;

# 最新版本的Rust编译器需要一个现代版本的cargo。
RUN apt update && apt install -y curl build-essential \
    && if [ "$NEED_MIRROR" == "1" ]; then \
         # Use TUNA mirrors for rustup/rust dist files
         export RUSTUP_DIST_SERVER="https://mirrors.tuna.tsinghua.edu.cn/rustup"; \
         export RUSTUP_UPDATE_ROOT="https://mirrors.tuna.tsinghua.edu.cn/rustup/rustup"; \
         echo "Using TUNA mirrors for Rustup."; \
       fi; \
    # Force curl to use HTTP/1.1
    curl --proto '=https' --tlsv1.2 --http1.1 -sSf https://sh.rustup.rs | bash -s -- -y --profile minimal \
    && echo 'export PATH="/root/.cargo/bin:${PATH}"' >> /root/.bashrc

ENV PATH="/root/.cargo/bin:${PATH}"

RUN cargo --version && rustc --version

FROM base AS builder
USER root

WORKDIR /chainlink

# 从 uv.lock 文件插入依赖
COPY pyproject.toml uv.lock ./

# 1. 安装 uv 到系统路径
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN chmod +x /usr/local/bin/uv

# 创建虚拟环境
RUN python3 -m venv /chainlink/.venv
ENV PATH="/chainlink/.venv/bin:$PATH"

# 确保 pip 是最新的
RUN /chainlink/.venv/bin/python -m ensurepip --upgrade && \
    /chainlink/.venv/bin/python -m pip install --upgrade pip setuptools wheel

# uv将索引url记录到uv.lock中，但不会在多个索引之间进行故障切换
RUN --mount=type=cache,id=ragflow_uv,target=/root/.cache/uv,sharing=locked \
    if [ "$NEED_MIRROR" == "1" ]; then \
        sed -i 's|pypi.org|mirrors.aliyun.com/pypi|g' uv.lock; \
    else \
        sed -i 's|mirrors.aliyun.com/pypi|pypi.org|g' uv.lock; \
    fi; \
    if [ "$LIGHTEN" == "1" ]; then \
        uv sync --python 3.10 --frozen; \
    else \
        uv sync --python 3.10 --frozen --all-extras; \
    fi;



FROM base AS production
USER root

WORKDIR /chainlink
# Copy Python environment and packages
ENV VIRTUAL_ENV=/chainlink/.venv
COPY --from=builder ${VIRTUAL_ENV} ${VIRTUAL_ENV}
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"

RUN ${VIRTUAL_ENV}/bin/python -m pip install --upgrade pip

ENV PYTHONPATH=/chainlink/

COPY api api
COPY conf conf
COPY deepdoc deepdoc
COPY rag rag
COPY text_check text_check
COPY agent agent
COPY graphrag graphrag
COPY pyproject.toml uv.lock ./
COPY check_license.py ./
COPY rails_config rails_config

COPY conf/service_conf.yaml ./conf/service_conf.yaml
COPY docker/entrypoint.sh ./
RUN chmod +x ./entrypoint*.sh

ENTRYPOINT ["./entrypoint.sh"]