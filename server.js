import express from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const app = express();
const PORT = Number(process.env.PORT) || 3000;
const HOST = process.env.HOST || '127.0.0.1';

const DEFAULT_HTML = 'ActaNext-Desk-AR.html';

const ALLOWED_HTML_FILES = new Set(
  fs
    .readdirSync(__dirname, { withFileTypes: true })
    .filter((entry) => entry.isFile() && entry.name.endsWith('.html'))
    .map((entry) => entry.name)
);

app.disable('x-powered-by');

app.get('/healthz', (_req, res) => {
  res.json({ ok: true });
});

app.get('/', (_req, res) => {
  res.sendFile(path.join(__dirname, DEFAULT_HTML));
});

app.get('/:file', (req, res, next) => {
  const filename = req.params.file;
  if (ALLOWED_HTML_FILES.has(filename)) {
    return res.sendFile(path.join(__dirname, filename));
  }
  return next();
});

app.use((_req, res) => {
  res.status(404).send('Not Found');
});

app.listen(PORT, HOST, () => {
  console.log(`ActaNext Matn Desk listening on http://${HOST}:${PORT}`);
});
