// http://localhost:3191 -> /api to the preview API, everything else to `next dev`. Same paths as infra/nginx.conf.
import http from 'node:http';
import net from 'node:net';

const API = 3192, WEB = 3193;
const target = (url) => url.startsWith('/api/') ? {port: API, path: url.slice(4)} : {port: WEB, path: url};

const server = http.createServer((req, res) => {
  const {port, path} = target(req.url);
  const up = http.request({host: '127.0.0.1', port, path, method: req.method, headers: req.headers}, (r) => {
    res.writeHead(r.statusCode, r.headers);
    r.pipe(res);
  });
  up.on('error', () => { if (!res.headersSent) res.writeHead(502); res.end('The preview is still starting. Try again.'); });
  req.pipe(up);
});
server.on('upgrade', (req, socket, head) => {
  const {port, path} = target(req.url);
  const up = net.connect(port, '127.0.0.1', () => {
    const lines = [`${req.method} ${path} HTTP/1.1`];
    for (let i = 0; i < req.rawHeaders.length; i += 2) lines.push(`${req.rawHeaders[i]}: ${req.rawHeaders[i + 1]}`);
    up.write(lines.join('\r\n') + '\r\n\r\n');
    up.write(head);
    up.pipe(socket).pipe(up);
  });
  up.on('error', () => socket.destroy());
  socket.on('error', () => up.destroy());
});
server.listen(3191, '127.0.0.1', () => console.log('Preview: http://localhost:3191'));
