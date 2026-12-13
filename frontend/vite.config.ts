import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [{
    name: 'dotacoach-page-routes',
    transformIndexHtml() {
      // Mark an intended arrival before the first paint. Direct visits and Back stay native.
      return [{ tag: 'script', injectTo: 'head-prepend', children: `try {
        const key = 'dotacoach-route-v1';
        const route = JSON.parse(sessionStorage.getItem(key));
        sessionStorage.removeItem(key);
        if (route && route.href === location.href && route.expire > Date.now() &&
            (route.kind === 'ink' || route.kind === 'quick') &&
            localStorage.getItem('dotacoach-effects') !== 'low' &&
            !matchMedia('(prefers-reduced-motion: reduce)').matches) {
          document.documentElement.dataset.routeIn = route.kind;
        }
      } catch {}` }];
    },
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
