const express = require('express');
const fs = require('fs');
const path = require('path');
const store = require('./src/store');
const sentry = require('./src/sentry');
const seo = require('./src/seo');
const { getPoolHealth } = require('./src/poolHealth');
const { getReactionEngineStatus, requestOwnPairingCode } = require('./src/freePool');
const crypto = require('crypto');
const {
  parseWhatsAppPostLink,
  parseBulkLinks,
  fetchChannelMetadata,
  verifyChannelPost
} = require('./src/linkParser');
const {
  checkProviderBalance,
  syncProviderServices
} = require('./src/providers');
const runner = require('./src/runner');
const toolsHub = require('./src/toolsHub');
const extraTools = require('./src/extraTools');
const { Readable } = require('stream');

sentry.initSentry();

const app = express();
const PORT = Number(process.env.PORT) || 3000;
const HOST = '0.0.0.0';
const APP_VERSION = require('./package.json').version || '4.2.1';
const STARTED_AT = Date.now();

app.disable('x-powered-by');
app.use(express.json({ limit: '4mb' }));
app.use(express.urlencoded({ extended: true }));

// CORS terbatas: same-origin secara default. Origin tambahan hanya bila
// didaftarkan eksplisit di CORS_ORIGINS (pisah koma). Tidak lagi '*'.
const CORS_ORIGINS = String(process.env.CORS_ORIGINS || '')
  .split(',')
  .map((o) => o.trim())
  .filter(Boolean);
if (process.env.APP_URL) CORS_ORIGINS.push(process.env.APP_URL.replace(/\/+$/, ''));
app.use((req, res, next) => {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.setHeader('X-Frame-Options', 'SAMEORIGIN');
  const origin = req.headers.origin;
  if (origin && CORS_ORIGINS.includes(origin)) {
    res.setHeader('Access-Control-Allow-Origin', origin);
    res.setHeader('Vary', 'Origin');
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,DELETE,OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  }
  if (req.method === 'OPTIONS') return res.sendStatus(204);
  next();
});

// --- Auth admin minimal ---
// ADMIN_TOKEN di env untuk deployment publik. Tanpa token, endpoint
// destruktif/konfigurasi hanya boleh dari loopback (perangkat sendiri).
function isLoopback(req) {
  const ip = String(req.socket?.remoteAddress || '');
  return ip === '127.0.0.1' || ip === '::1' || ip === '::ffff:127.0.0.1';
}
function isAdmin(req) {
  const token = String(process.env.ADMIN_TOKEN || '');
  if (!token) return isLoopback(req);
  const header = String(req.headers.authorization || '');
  const provided = header.startsWith('Bearer ') ? header.slice(7) : '';
  if (!provided || provided.length !== token.length) return false;
  return crypto.timingSafeEqual(Buffer.from(provided), Buffer.from(token));
}
function requireAdmin(req, res, next) {
  if (isAdmin(req)) return next();
  return res.status(401).json({
    ok: false,
    error: process.env.ADMIN_TOKEN
      ? 'Butuh token admin (Authorization: Bearer <ADMIN_TOKEN>).'
      : 'Endpoint ini hanya dari perangkat sendiri, atau set ADMIN_TOKEN.'
  });
}

// --- Rate limit in-memory per IP ---
const rateBuckets = new Map();
function rateLimit({ windowMs, max, key }) {
  return (req, res, next) => {
    const bucketKey = `${key}:${req.socket?.remoteAddress || 'unknown'}`;
    const now = Date.now();
    const bucket = (rateBuckets.get(bucketKey) || []).filter((t) => now - t < windowMs);
    if (bucket.length >= max) {
      return res.status(429).json({ ok: false, error: 'Terlalu banyak permintaan, coba lagi nanti.' });
    }
    bucket.push(now);
    rateBuckets.set(bucketKey, bucket);
    if (rateBuckets.size > 5000) rateBuckets.clear();
    next();
  };
}
const apiRateLimit = rateLimit({ windowMs: 60_000, max: 120, key: 'api' });
const campaignRateLimit = rateLimit({ windowMs: 10 * 60_000, max: 10, key: 'campaign' });

// Aset biner (logo/favicon/ikon PWA) yang ditanam sebagai base64 — lihat src/staticAssets.js
const STATIC_ASSETS = require('./src/staticAssets');
Object.entries(STATIC_ASSETS).forEach(([route, asset]) => {
  app.get(route, (req, res) => {
    res.setHeader('Content-Type', asset.mime);
    res.setHeader('Cache-Control', 'public, max-age=604800, immutable');
    res.end(Buffer.from(asset.base64, 'base64'));
  });
});

app.use(
  // index:false — jangan sajikan index.html dari static middleware agar
  // fallback app.get('*') bisa meng-inject meta SEO per ?tool=<slug>
  express.static(path.join(__dirname, 'public'), {
    index: false,
    setHeaders: (res, filePath) => {
      if (/\.(html|css|js)$/i.test(filePath)) {
        res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
      }
    }
  })
);

// Pastikan data store (Redis/file) sudah dimuat sebelum menangani API.
// Penting di serverless: cold start harus memuat dari Redis dulu.
app.use('/api', apiRateLimit, async (req, res, next) => {
  try {
    await store.ensureLoaded();
    next();
  } catch (err) {
    sentry.captureException(err, { url: req.originalUrl, method: req.method });
    next();
  }
});

// Health check — selalu JSON, dipakai uptime monitor & dashboard status
app.get('/api/health', async (req, res) => {
  const isServerless = Boolean(process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME);
  const [dbPing, pool] = await Promise.all([
    store.pingDb(),
    getPoolHealth().catch(() => null)
  ]);
  // ok = aplikasi & DB responsif. Pool gateway eksternal bersifat informatif —
  // bila semua gateway down, app tetap sehat (tool lain tetap jalan),
  // dashboard /?tool=status yang menampilkan detail.
  const ok = dbPing.ok;
  res.status(ok ? 200 : 503).json({
    ok,
    timestamp: new Date().toISOString(),
    uptimeSec: Math.round((Date.now() - STARTED_AT) / 1000),
    version: APP_VERSION,
    serverless: isServerless,
    db: { ...store.getDbInfo(), ping: dbPing },
    pool: pool
      ? {
          onlineCount: pool.onlineCount,
          totalCount: pool.totalCount,
          checkedAt: pool.checkedAt,
          cached: pool.cached
        }
      : null,
    sentry: sentry.isEnabled()
  });
});

// Status pool gateway gratis (dashboard) — cache 30 detik di src/poolHealth.js
app.get('/api/health/pool', async (req, res) => {
  try {
    const force = req.query.refresh === '1';
    const pool = await getPoolHealth({ force });
    res.json({ ok: true, ...pool });
  } catch (err) {
    sentry.captureException(err, { url: req.originalUrl, method: req.method });
    res.status(500).json({ ok: false, error: err.message });
  }
});

// Beacon error dari frontend (tanpa SDK Sentry di browser).
// Frontend POST { message, stack, url } — disimpan sebagai log + Sentry.
app.post('/api/client-error', (req, res) => {
  try {
    const { message = '', stack = '', url = '' } = req.body || {};
    const msg = String(message).slice(0, 500);
    if (msg) {
      runner.log('error', `Client error: ${msg}`, null, { url: String(url).slice(0, 300) });
      const err = new Error(msg);
      if (stack) err.stack = String(stack).slice(0, 2000);
      sentry.captureException(err, { url: String(url).slice(0, 300), method: 'CLIENT' });
    }
  } catch {
    // Abaikan — beacon tidak boleh gagalkan request
  }
  res.json({ ok: true });
});

// Bootstrap state
app.get('/api/state', (req, res) => {
  const isServerless = Boolean(process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME);
  const admin = isAdmin(req);
  res.json({
    ok: true,
    serverless: isServerless,
    version: APP_VERSION,
    admin,
    activeProviderId: store.data.activeProviderId,
    sandboxBalance: store.data.sandboxBalance,
    // Secret provider tidak pernah keluar plaintext.
    providers: store.getProvidersPublic(),
    // Riwayat/log bersifat privat: hanya admin yang melihatnya.
    campaigns: admin ? store.getCampaigns() : [],
    logs: admin ? store.data.logs.slice(0, 120) : [],
    reactionEngine: getReactionEngineStatus()
  });
});

// Pairing akun sendiri (admin saja). Mengembalikan kode untuk dimasukkan
// di WhatsApp -> Perangkat tertaut. Nomor tidak disimpan.
app.post('/api/reaction/pair', requireAdmin, async (req, res) => {
  try {
    const result = await requestOwnPairingCode(req.body?.phone);
    res.json({ ok: true, ...result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

app.get('/api/reaction/status', (req, res) => {
  res.json({ ok: true, ...getReactionEngineStatus() });
});


// Validasi & ambil pratinjau Link Postingan Saluran WhatsApp
app.post('/api/parse-link', async (req, res) => {
  try {
    const { mode = 'single', input = '', fetchPreview = true } = req.body || {};
    if (mode === 'bulk') {
      const bulk = parseBulkLinks(input);
      let firstMeta = null;
      if (fetchPreview && bulk.validLinks.length > 0) {
        firstMeta = await fetchChannelMetadata(bulk.validLinks[0]);
      }
      return res.json({
        ok: true,
        mode: 'bulk',
        validLinks: bulk.validLinks,
        invalidLinks: bulk.invalidLinks,
        preview: firstMeta
      });
    }

    const parsed = parseWhatsAppPostLink(input);
    if (!parsed.valid) {
      return res.json({ ok: true, valid: false, error: parsed.error });
    }

    const [previewRaw, verified] = await Promise.all([
      fetchPreview
        ? fetchChannelMetadata(parsed)
        : Promise.resolve({
            channelName: `Saluran WhatsApp (${parsed.channelCode.slice(0, 10)}…)`,
            postSnippet: `Postingan #${parsed.postId}`,
            avatarUrl: null,
            fetchedLive: false
          }),
      verifyChannelPost(parsed)
    ]);

    const preview = {
      ...previewRaw,
      channelName: verified.channelName || previewRaw.channelName,
      avatarUrl: verified.avatarUrl || previewRaw.avatarUrl,
      followers: verified.followers || null,
      exists: verified.exists,
      verifyReason: verified.reason || null
    };

    return res.json({
      ok: true,
      valid: true,
      parsed,
      preview,
      verified,
      warning:
        verified.exists === false
          ? verified.reason
          : verified.exists === null
            ? verified.reason
            : null
    });
  } catch (err) {
    res.status(500).json({ ok: false, error: err.message });
  }
});

// Simpan atau tambah Provider API
app.post('/api/providers', requireAdmin, async (req, res) => {
  try {
    const saved = store.upsertProvider(req.body || {});
    runner.log('info', `Konfigurasi provider "${saved.name}" berhasil disimpan.`);
    await store.flush();
    res.json({ ok: true, provider: store.sanitizeProvider(saved), activeProviderId: store.data.activeProviderId });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Aktifkan Provider
app.post('/api/providers/:id/activate', requireAdmin, async (req, res) => {
  try {
    const prov = store.setActiveProvider(req.params.id);
    runner.log('info', `Provider aktif diubah ke "${prov.name}".`);
    await store.flush();
    res.json({ ok: true, activeProviderId: prov.id, provider: store.sanitizeProvider(prov) });
  } catch (err) {
    res.status(404).json({ ok: false, error: err.message });
  }
});

// Hapus Provider Kustom
app.delete('/api/providers/:id', requireAdmin, async (req, res) => {
  try {
    store.deleteProvider(req.params.id);
    await store.flush();
    res.json({
      ok: true,
      providers: store.getProvidersPublic(),
      activeProviderId: store.data.activeProviderId
    });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Tes Koneksi & Cek Saldo API
app.post('/api/providers/:id/check-balance', requireAdmin, async (req, res) => {
  try {
    const prov = store.getProvider(req.params.id);
    if (!prov) return res.status(404).json({ ok: false, error: 'Provider tidak ditemukan.' });

    const result = await checkProviderBalance(prov);
    runner.log(
      'success',
      `Tes koneksi "${prov.name}" berhasil${
        result.balance !== null
          ? ` — Saldo: ${result.currency} ${Number(result.balance).toLocaleString('id-ID')}`
          : ''
      }.`
    );
    res.json({ ok: true, result, provider: store.sanitizeProvider(prov) });
  } catch (err) {
    runner.log('error', `Tes koneksi gagal: ${err.message}`);
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Sinkronisasi Layanan dari SMM Panel
app.post('/api/providers/:id/sync-services', requireAdmin, async (req, res) => {
  try {
    const prov = store.getProvider(req.params.id);
    if (!prov) return res.status(404).json({ ok: false, error: 'Provider tidak ditemukan.' });

    const filterOnlyWhatsApp = req.body?.filterOnlyWhatsApp !== false;
    const syncRes = await syncProviderServices(prov, filterOnlyWhatsApp);
    runner.log(
      'success',
      `Sinkronisasi layanan "${prov.name}" selesai: ${syncRes.services.length} layanan dimuat (${syncRes.autoMappedCount} emoji otomatis dipetakan).`
    );
    res.json({ ok: true, ...syncRes, provider: store.sanitizeProvider(prov) });
  } catch (err) {
    runner.log('error', `Gagal sinkronisasi layanan: ${err.message}`);
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Top-up / Reset Saldo Sandbox
app.post('/api/sandbox/topup', requireAdmin, async (req, res) => {
  const amount = Number(req.body?.amount) || 250000;
  store.data.sandboxBalance = amount;
  const sbx = store.getProvider('prov_sandbox');
  if (sbx) {
    sbx.lastBalance = {
      balance: amount,
      currency: 'IDR',
      checkedAt: new Date().toISOString()
    };
  }
  store.save();
  runner.log('info', `Saldo Mode Simulasi diatur ulang menjadi Rp ${amount.toLocaleString('id-ID')}.`);
  await store.flush();
  res.json({ ok: true, sandboxBalance: amount, provider: store.sanitizeProvider(sbx) });
});

// Buat & Jalankan Kampanye Pengiriman Reaction
app.post('/api/campaigns', requireAdmin, campaignRateLimit, async (req, res) => {
  try {
    const {
      mode = 'single',
      linkInput = '',
      providerId,
      reactions = [],
      pacing = {},
      channelNameHint = ''
    } = req.body || {};

    let validLinks = [];
    if (mode === 'bulk') {
      const parsedBulk = parseBulkLinks(linkInput);
      if (parsedBulk.validLinks.length === 0) {
        return res.status(400).json({
          ok: false,
          error:
            parsedBulk.invalidLinks[0]?.error ||
            'Tidak ada link postingan Saluran WhatsApp yang valid.'
        });
      }
      validLinks = parsedBulk.validLinks;
    } else {
      const parsed = parseWhatsAppPostLink(linkInput);
      if (!parsed.valid) {
        return res.status(400).json({ ok: false, error: parsed.error });
      }
      validLinks = [{ ...parsed, channelName: channelNameHint || undefined }];
    }

    // ---------------------------------------------------------------
    // VERIFIKASI LINK KE WHATSAPP
    // Gateway "API gratis" menerima link apa pun dan tetap membalas
    // "queued" (termasuk channel yang tidak ada) sehingga UI bisa
    // melaporkan sukses palsu. Karena itu link diverifikasi lebih dulu:
    // bila channel/postingan tidak ditemukan, request tidak dikirim.
    // ---------------------------------------------------------------
    const skipVerification =
      req.body?.skipVerification === true || req.body?.skipVerification === 'true';
    let verification = [];
    if (!skipVerification) {
      const toCheck = validLinks.slice(0, 5);
      const results = await Promise.all(toCheck.map((l) => verifyChannelPost(l)));
      const deadIndex = results.findIndex((r) => r.exists === false);
      if (deadIndex >= 0) {
        const dead = toCheck[deadIndex];
        return res.status(400).json({
          ok: false,
          error:
            results[deadIndex].reason ||
            `Link postingan tidak ditemukan di WhatsApp: ${dead.normalizedUrl}`,
          verification: results.map((r, i) => ({
            link: toCheck[i].normalizedUrl,
            exists: r.exists,
            channelName: r.channelName,
            reason: r.reason
          }))
        });
      }
      toCheck.forEach((link, i) => {
        if (results[i].channelName) link.channelName = results[i].channelName;
      });
      verification = results.map((r, i) => ({
        link: toCheck[i].normalizedUrl,
        exists: r.exists,
        channelName: r.channelName,
        followers: r.followers,
        avatarUrl: r.avatarUrl
      }));
    }

    const isServerless = Boolean(process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME);
    const chosenProvId = providerId || store.data.activeProviderId;
    const chosenProv = store.getProvider(chosenProvId);
    const shouldAwait =
      isServerless || (validLinks.length === 1 && chosenProv?.type === 'free_pool');

    const campaign = await runner.createAndStartCampaign({
      providerId: chosenProvId,
      links: validLinks,
      // Quantity bukan setting API: abaikan nilai klien, campaign selalu
      // memakai maksimum gateway dengan cap keamanan internal.
      reactions: (Array.isArray(reactions) ? reactions : []).map((r) => ({
        emoji: r?.emoji,
        serviceIdOverride: r?.serviceIdOverride
      })),
      pacing: {
        ...pacing,
        intervalMs: Number(pacing?.intervalMs ?? pacing?.delayMs ?? 1200)
      },
      awaitCompletion: shouldAwait
    });

    if (verification.length > 0) {
      campaign.verification = verification;
      const named = verification.find((v) => v.channelName);
      if (named?.channelName) campaign.channelName = named.channelName;
      store.save();
    }

    await store.flush();
    res.json({
      ok: true,
      campaign,
      verification,
      logs: shouldAwait ? store.data.logs.slice(0, 40) : undefined
    });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Batalkan Kampanye Berjalan
app.post('/api/campaigns/:id/cancel', (req, res) => {
  try {
    const campaign = runner.cancelCampaign(req.params.id);
    res.json({ ok: true, campaign });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Cek / Sinkronisasi Status Order dari SMM Panel
app.post('/api/campaigns/:id/refresh-status', requireAdmin, async (req, res) => {
  try {
    const campaign = await runner.refreshCampaignStatuses(req.params.id);
    res.json({ ok: true, campaign });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Bersihkan Riwayat Kampanye yang Sudah Selesai
app.delete('/api/campaigns', requireAdmin, async (req, res) => {
  store.data.campaigns = store.data.campaigns.filter((c) => c.status === 'running');
  store.save();
  await store.flush();
  res.json({ ok: true, campaigns: store.data.campaigns });
});

// Bersihkan Log
app.delete('/api/logs', requireAdmin, async (req, res) => {
  store.data.logs = [];
  store.save();
  await store.flush();
  res.json({ ok: true });
});

// Server-Sent Events (Real-Time Stream)
app.get('/api/events', (req, res) => {
  const isServerless = Boolean(process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME);
  res.setHeader('Content-Type', 'text/event-stream');
  res.setHeader('Cache-Control', 'no-cache, no-transform');
  res.setHeader('Connection', isServerless ? 'close' : 'keep-alive');
  res.setHeader('X-Accel-Buffering', 'no');
  res.flushHeaders?.();

  res.write(`event: connected\ndata: ${JSON.stringify({ time: new Date().toISOString() })}\n\n`);

  if (isServerless) {
    return res.end();
  }

  const onSse = ({ event, payload }) => {
    res.write(`event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`);
  };

  runner.on('sse', onSse);

  const heartbeat = setInterval(() => {
    res.write(': heartbeat\n\n');
  }, 15000);

  req.on('close', () => {
    clearInterval(heartbeat);
    runner.off('sse', onSse);
  });
});

// =========================================================================
// D4TECH MULTI-TOOLS FREE ENDPOINTS
// =========================================================================

// 1. Sosmed & TikTok Downloader Tanpa Watermark
app.post('/api/tools/downloader', async (req, res) => {
  try {
    const result = await toolsHub.downloadMedia(req.body?.url);
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Proxy unduh langsung (attachment) agar file langsung tersimpan ke perangkat
app.get('/api/tools/proxy-download', async (req, res) => {
  try {
    const rawUrl = String(req.query.url || '').trim();
    const filename = String(req.query.filename || 'd4tech-media.mp4').replace(/[^a-zA-Z0-9._-]/g, '_');
    const parsed = new URL(rawUrl);
    if (!['https:', 'http:'].includes(parsed.protocol)) {
      return res.status(400).send('Protokol tidak diizinkan.');
    }
    const host = parsed.hostname.toLowerCase();
    if (
      host === 'localhost' ||
      host.startsWith('127.') ||
      host.startsWith('10.') ||
      host.startsWith('192.168.') ||
      host.startsWith('169.254.') ||
      host === '0.0.0.0'
    ) {
      return res.status(403).send('Host tidak diizinkan.');
    }

    const isInline = String(req.query.inline || '') === '1';
    const upstreamHeaders = {
      'User-Agent':
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'
    };
    if (host.endsWith('apiapi2.lat')) {
      upstreamHeaders.Referer = 'https://ogmp3.com/';
    }
    if (req.headers.range) {
      upstreamHeaders.Range = req.headers.range;
    }

    const upstream = await fetch(parsed.toString(), { headers: upstreamHeaders });
    if (!upstream.ok || !upstream.body) {
      return res.redirect(parsed.toString());
    }
    res.status(upstream.status);
    res.setHeader(
      'Content-Type',
      upstream.headers.get('content-type') || 'application/octet-stream'
    );
    const cl = upstream.headers.get('content-length');
    if (cl) res.setHeader('Content-Length', cl);
    const cr = upstream.headers.get('content-range');
    if (cr) res.setHeader('Content-Range', cr);
    res.setHeader(
      'Content-Disposition',
      isInline ? `inline; filename="${filename}"` : `attachment; filename="${filename}"`
    );
    Readable.fromWeb(upstream.body).pipe(res);
  } catch {
    res.status(400).send('Gagal mengunduh berkas.');
  }
});

// 2. TikTok Profile Stalker
app.post('/api/tools/stalk-tiktok', async (req, res) => {
  try {
    const result = await toolsHub.stalkTikTokProfile(req.body?.username);
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 3. WhatsApp Channel Info & Stalker
app.post('/api/tools/stalk-wa', async (req, res) => {
  try {
    const result = await toolsHub.stalkWhatsAppChannel(req.body?.url);
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 4. AI Background Remover
app.post('/api/tools/removebg', async (req, res) => {
  try {
    const result = await toolsHub.removeImageBackground({
      imageBase64: req.body?.imageBase64,
      imageUrl: req.body?.imageUrl
    });
    res.json({ ok: true, ...result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 5. YouTube Search (Cari Lagu / Video)
app.post('/api/tools/yt-search', async (req, res) => {
  try {
    const items = await toolsHub.searchYouTubeVideos(req.body?.query);
    res.json({ ok: true, items });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 6. YouTube to MP3 Multi-Bitrate (64, 96, 128, 192, 256, 320 kbps)
app.post('/api/tools/ytmp3', async (req, res) => {
  try {
    const result = await toolsHub.convertYouTubeMp3({
      url: req.body?.url,
      quality: req.body?.quality
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 7. AI Roaster & Skor Aura Akun TikTok
app.post('/api/tools/roast-tiktok', async (req, res) => {
  try {
    const result = await extraTools.roastTikTokAccount({
      username: req.body?.username,
      mode: req.body?.mode
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 8. AI Foto HD Enhancer (Remini)
app.post('/api/tools/remini', async (req, res) => {
  try {
    const result = await extraTools.enhancePhotoHd({
      imageBase64: req.body?.imageBase64,
      imageUrl: req.body?.imageUrl
    });
    res.json({ ok: true, ...result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 9. AI Image Generator (Text to Image HD)
app.post('/api/tools/ai-image', async (req, res) => {
  try {
    const result = await extraTools.generateAiImage({
      prompt: req.body?.prompt,
      ratio: req.body?.ratio,
      style: req.body?.style
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 10. Voice Over Narator Konten (Dracin BGM + Gemini AI + Multi-Bahasa TTS MP3)
app.post('/api/tools/tts', async (req, res) => {
  try {
    const result = await extraTools.synthesizeTtsMp3({
      text: req.body?.text,
      lang: req.body?.lang,
      engine: req.body?.engine,
      speed: req.body?.speed,
      music: req.body?.music
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 11. Pencari Lirik Lagu untuk Kartu Lirik Estetik
app.post('/api/tools/lyrics', async (req, res) => {
  try {
    const items = await extraTools.searchSongLyrics({
      query: req.body?.query
    });
    res.json({ ok: true, items });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 12. Detektif Username OSINT Scanner (16+ Platform)
app.post('/api/tools/osint', async (req, res) => {
  try {
    const result = await extraTools.scanUsernameOsint({
      username: req.body?.username
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 13. Pembongkar Link Mencurigakan & Pelacak Server IP
app.post('/api/tools/scan-link', async (req, res) => {
  try {
    const result = await extraTools.unshortenAndScanUrl({
      url: req.body?.url
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 14. Pemendek Link Gratis (Shortlink)
app.post('/api/tools/shortlink', async (req, res) => {
  try {
    const result = await extraTools.createShortUrl({
      url: req.body?.url,
      provider: req.body?.provider
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 15. QR Matrix Base64 (ECC High 30% agar aman dipasang Logo Tengah)
app.post('/api/tools/qr-base', async (req, res) => {
  try {
    const text = String(req.body?.text || '').trim();
    if (!text) return res.status(400).json({ ok: false, error: 'Masukkan teks atau URL untuk QR Code.' });
    const qrRes = await fetch(
      `https://api.qrserver.com/v1/create-qr-code/?size=760x760&ecc=H&margin=2&data=${encodeURIComponent(text)}`
    );
    if (!qrRes.ok) throw new Error('Gagal membuat matriks QR Code.');
    const arr = await qrRes.arrayBuffer();
    res.json({
      ok: true,
      qrDataUrl: `data:image/png;base64,${Buffer.from(arr).toString('base64')}`
    });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 16. Emoji Mix Kitchen Sticker Combiner (Official Google CDN)
app.post('/api/tools/emojimix', async (req, res) => {
  try {
    const result = await extraTools.combineEmojiKitchen({
      emoji1: req.body?.emoji1,
      emoji2: req.body?.emoji2
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 17. Pendeteksi Judul Lagu FYP / Shazam Audio Recognizer
app.post('/api/tools/shazam', async (req, res) => {
  try {
    const result = await extraTools.recognizeMusicShazam({
      audioBase64: req.body?.audioBase64 || req.body?.mediaBase64,
      audioUrl: req.body?.audioUrl
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// 18. AI Perangkum Video YouTube, Transkrip & Thumbnail 4K
app.post('/api/tools/yt-summary', async (req, res) => {
  try {
    const result = await extraTools.summarizeAndTranscribeYoutube({
      url: req.body?.url
    });
    res.json({ ok: true, result });
  } catch (err) {
    res.status(400).json({ ok: false, error: err.message });
  }
});

// Pastikan seluruh endpoint /api/* selalu mengembalikan JSON (bukan HTML)
app.all('/api/*', (req, res) => {
  res.status(404).json({
    ok: false,
    error: `Endpoint API tidak ditemukan: ${req.method} ${req.originalUrl || req.url}`
  });
});

// Global error handler agar kegagalan body-parser / runtime pada /api/* tetap berformat JSON
app.use((err, req, res, next) => {
  sentry.captureException(err, { url: req.originalUrl, method: req.method, status: err.status });
  if (req.path && req.path.startsWith('/api')) {
    const isTooLarge =
      err.type === 'entity.too.large' || err.status === 413 || /too large/i.test(err.message || '');
    const status = isTooLarge ? 413 : err.status || 500;
    return res.status(status).json({
      ok: false,
      error: isTooLarge
        ? 'Ukuran data yang dikirim melebihi batas server (4 MB). Untuk audio/video, potong klip 10–15 detik (aplikasi melakukannya otomatis saat memilih berkas).'
        : err.message || 'Terjadi kesalahan internal pada server.'
    });
  }
  next(err);
});

// =========================================================================
// SEO: sitemap, robots, dan injeksi meta per tool (?tool=<slug>)
// =========================================================================
function getBaseUrl(req) {
  if (process.env.APP_URL) return String(process.env.APP_URL).replace(/\/+$/, '');
  const proto = req.headers['x-forwarded-proto'] || req.protocol || 'https';
  const host = req.headers['x-forwarded-host'] || req.headers.host || 'localhost:3000';
  return `${proto}://${host}`;
}

app.get('/sitemap.xml', (req, res) => {
  res.setHeader('Content-Type', 'application/xml; charset=utf-8');
  res.setHeader('Cache-Control', 'public, max-age=3600');
  res.send(seo.buildSitemap(getBaseUrl(req)));
});

app.get('/robots.txt', (req, res) => {
  res.setHeader('Content-Type', 'text/plain; charset=utf-8');
  res.setHeader('Cache-Control', 'public, max-age=3600');
  res.send(seo.buildRobots(getBaseUrl(req)));
});

// Cache HTML shell + hasil injeksi per slug (index.html jarang berubah)
let _indexHtmlCache = null;
const _seoHtmlCache = new Map();
function readIndexHtml() {
  if (_indexHtmlCache) return _indexHtmlCache;
  _indexHtmlCache = fs.readFileSync(path.join(__dirname, 'public', 'index.html'), 'utf8');
  return _indexHtmlCache;
}

// Fallback SPA ke index.html (hanya non-API) + injeksi SEO per tool
app.get('*', (req, res) => {
  try {
    const slug = seo.resolveSlug(req.query.tool);
    const base = getBaseUrl(req);
    const canonical = slug ? `${base}/?tool=${encodeURIComponent(slug)}` : `${base}/`;
    const cacheKey = slug || '__home__';
    if (!_seoHtmlCache.has(cacheKey)) {
      const data = seo.getToolSeo(slug) || seo.getDefaultSeo();
      _seoHtmlCache.set(cacheKey, seo.injectSeo(readIndexHtml(), data, canonical));
    }
    res.setHeader('Content-Type', 'text/html; charset=utf-8');
    res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
    res.send(_seoHtmlCache.get(cacheKey));
  } catch (err) {
    sentry.captureException(err, { url: req.originalUrl, method: req.method });
    res.sendFile(path.join(__dirname, 'public', 'index.html'));
  }
});

if (require.main === module) {
  app.listen(PORT, HOST, () => {
    console.log(`D4Tech Hub berjalan di http://${HOST}:${PORT}`);
  });
}

module.exports = app;
