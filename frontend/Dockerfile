# 构建：node + vite；ARG NPM_REGISTRY 便于走镜像源
FROM node:20-alpine AS build
ARG NPM_REGISTRY=https://registry.npmmirror.com
WORKDIR /app
COPY package.json ./
RUN npm config set registry ${NPM_REGISTRY} && npm install
COPY . .
RUN npm run build

# 运行：nginx 托管静态文件并反代 /api
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
