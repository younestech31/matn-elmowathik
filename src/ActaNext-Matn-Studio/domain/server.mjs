import { createServer } from 'node:net';
import { existsSync, unlinkSync, chmodSync } from 'node:fs';
import { handle } from './authority.mjs';
const path = process.env.AX_RULES_SOCKET || process.cwd() + '/storage/rules.sock';
if (existsSync(path)) unlinkSync(path);
const server = createServer((socket) => {
  let buf = '',
    got = false;
  socket.setTimeout(12000, () => socket.destroy());
  socket.setEncoding('utf8');
  socket.on('error', () => {});
  socket.on('data', (s) => {
    if (got) return;
    buf += s;
    if (buf.length > 5500000) return socket.destroy();
    if (!buf.includes('\n')) return;
    got = true;
    try {
      let result = handle(JSON.parse(buf));
      socket.end(JSON.stringify({ ok: true, result }) + '\n');
    } catch (err) {
      socket.end(
        JSON.stringify({
          ok: false,
          code: err.public ? err.code : 'INVALID',
          message: err.public ? err.message : 'تعذّر قبول البيانات، راجع القيم المدخلة.',
          detail: err.public ? err.detail : [],
        }) + '\n',
      );
    }
  });
});
server.listen(path, () => {
  chmodSync(path, 0o600);
  console.log('Matn rules ready');
});
