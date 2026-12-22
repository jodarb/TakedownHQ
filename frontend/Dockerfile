# Desarrollo (target `dev`, el de docker-compose.yml): servidor de Vite con recarga en caliente.
FROM node:22-alpine AS dev

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev"]

# Logo de empresa opcional (src/lib/companyLogo.ts): compose sustituye esta etapa vacía por la
# raíz del repo (`additional_contexts: branding`, filtrada por el .dockerignore de la raíz). Sin
# ella, o sin logos, la imagen se compila igual, sin logo.
FROM scratch AS branding

# Compilación de la UI (typecheck incluido).
FROM dev AS build
COPY --from=branding logo-light.pn[g] logo-dark.pn[g] /branding/
ENV BRANDING_DIR=/branding
RUN npm run build

# Producción (target `prod`, el de docker-compose.prod.yml): nginx sin privilegios sirve la UI
# compilada y reenvía /api al backend.
FROM nginxinc/nginx-unprivileged:1.27-alpine AS prod

COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY nginx/security-headers.conf /etc/nginx/security-headers.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
