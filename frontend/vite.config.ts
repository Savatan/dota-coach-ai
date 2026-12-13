import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [{
    name: 'dotacoach-page-routes',
    configureServer(server) {
      server.middlewares.use((request, _response, next) => {
        request.url = request.url?.replace(/^\/(inspector|upload)\/?(?=\?|$)/, '/$1.html');
        next();
      });
    },
  }],
  build: { rollupOptions: { input: ['index.html', 'inspector.html', 'upload.html'] } },
  server: { host: '127.0.0.1', proxy: { '/api': 'http://127.0.0.1:8000' } },
});
