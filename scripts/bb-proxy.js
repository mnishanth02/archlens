/**
 * Bitbucket reverse proxy — run this on the company VM.
 *
 * Accepts HTTP requests on a local port and forwards them
 * to https://bitbucket.elevancehealth.com with all headers intact.
 *
 * Usage:
 *   node bb-proxy.js                          # defaults to port 8010
 *   node bb-proxy.js 9090                     # custom port
 *   BB_TARGET=https://other.host node bb-proxy.js
 */
const http = require("http");
const https = require("https");
const { URL } = require("url");

const TARGET = process.env.BB_TARGET || "https://bitbucket.elevancehealth.com";
const PORT = parseInt(process.argv[2], 10) || 8010;

const targetUrl = new URL(TARGET);

const server = http.createServer((req, res) => {
  const options = {
    hostname: targetUrl.hostname,
    port: 443,
    path: req.url,
    method: req.method,
    headers: {
      ...req.headers,
      host: targetUrl.hostname,        // override host header
    },
    // Accept self-signed certs if the corporate Bitbucket uses one
    rejectUnauthorized: false,
  };

  // Remove headers that shouldn't be forwarded
  delete options.headers["x-forwarded-for"];
  delete options.headers["x-forwarded-proto"];
  delete options.headers["x-forwarded-host"];

  const proxy = https.request(options, (proxyRes) => {
    // Remove hop-by-hop headers
    const headers = { ...proxyRes.headers };
    delete headers["transfer-encoding"];

    res.writeHead(proxyRes.statusCode, headers);
    proxyRes.pipe(res);
  });

  proxy.on("error", (err) => {
    console.error(`[proxy] ${req.method} ${req.url} → error: ${err.message}`);
    if (!res.headersSent) {
      res.writeHead(502, { "Content-Type": "application/json" });
    }
    res.end(JSON.stringify({ error: `Proxy error: ${err.message}` }));
  });

  req.pipe(proxy);

  // Log each request
  proxy.on("response", (proxyRes) => {
    console.log(`[proxy] ${req.method} ${req.url} → ${proxyRes.statusCode}`);
  });
});

server.listen(PORT, () => {
  console.log(`\n  Bitbucket proxy running on http://localhost:${PORT}`);
  console.log(`  Forwarding to ${TARGET}\n`);
  console.log(`  Next step: in another terminal, run:`);
  console.log(`    npx localtunnel --port ${PORT}\n`);
});
