FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev
COPY src ./src
COPY rules.json ./rules.json
COPY uploads ./uploads
ENV NODE_ENV=production
EXPOSE 8000
CMD ["npm","start"]
