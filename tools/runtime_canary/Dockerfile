# 官方 Linux/amd64 manifest 已由 MCR API 核实；不使用可变 tag。
FROM mcr.microsoft.com/playwright@sha256:3f936b2fe433744e8e63bb238a2659b9eb1fdd201d7aa65e4c43f2a84726f97c
WORKDIR /opt/wishcode-canary
# 构建上下文只有受信 canary，不含任何客户源码、凭据、仓库 Git 或主机 HOME。
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund --registry=https://registry.npmjs.org && npm cache clean --force
COPY canary.mjs ./
USER pwuser
CMD []
# env -i 清空启动环境；只显式传入非秘密运行常量，不透传宿主 env。
ENTRYPOINT ["/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", "HOME=/tmp", "LANG=C.UTF-8", "PLAYWRIGHT_BROWSERS_PATH=/ms-playwright", "node", "/opt/wishcode-canary/canary.mjs"]
