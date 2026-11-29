# Base: python:3.12-slim, the same image the API uses (already cached locally; Docker Hub
# pulls are blocked on the office network). Node is fetched from nodejs.org with Python,
# since the slim image has no curl.
FROM python:3.12-slim

ARG NODE_VERSION=22.12.0
RUN python -c "import os, glob, platform, tarfile, urllib.request; \
v = os.environ['NODE_VERSION']; \
arch = {'x86_64': 'x64', 'aarch64': 'arm64', 'arm64': 'arm64'}[platform.machine()]; \
path, _ = urllib.request.urlretrieve(f'https://nodejs.org/dist/v{v}/node-v{v}-linux-{arch}.tar.xz', '/tmp/node.tar.xz'); \
tarfile.open(path).extractall('/opt', filter='data'); \
os.rename(glob.glob('/opt/node-v*')[0], '/opt/node'); \
os.remove(path)"
ENV PATH="/opt/node/bin:${PATH}"

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npx next build

ENV NODE_ENV=production
EXPOSE 3000
# SAAKH_API_URL is read at request time (server-side only), so set it on the container, not at build.
CMD ["npx", "next", "start", "-p", "3000"]
