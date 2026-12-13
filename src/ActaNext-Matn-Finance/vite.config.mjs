import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';
export default defineConfig({
  root: 'web',
  base: '/desk/',
  publicDir: false,
  plugins: [vue()],
  build: {
    outDir: '../public/desk',
    emptyOutDir: true,
    target: 'es2022',
    commonjsOptions: { include: [/node_modules/, /domain/] },
    chunkSizeWarningLimit: 850,
  },
});
