'use strict';

/**
 * Pool gateway reaction Saluran WhatsApp untuk lingkungan eksperimen
 * perangkat sendiri (persetujuan eksplisit pemilik aplikasi).
 *
 * Gateway sesuai daftar pemilik:
 * 1. Berry / ReactionWA  — POST api.reactionwa.online/api/v2/react
 *    Kontrak asli project: body {url,reaction}, header x-api-key, dan
 *    Origin/Referer domain yang terikat pada key. GET /api/v2/status
 *    dengan parameter memang membalas antrean (teramati 2026-12-14,
 *    notifikasi sempat muncul) tetapi reaction TIDAK tampil di postingan,
 *    jadi jalur status tidak lagi dipakai untuk mengirim. Tanpa key
 *    milik sendiri Berry dilewati secara jujur, bukan diklaim terkirim.
 *    Health probe WAJIB tanpa parameter agar tidak ikut mengirim.
 * 2. Nathan              — GET nathan-react-wa.vercel.app/api/rch
 * 3. Leovan              — POST www.leovan.my.id/api/react (sesi cookie situsnya)
 * 4. API Cloud / XIYU    — GET api-cloud.my.id/tools/rchv2
 *
 * Kejujuran status:
 * - "online" pada health berarti endpoint merespons probe ringan
 *   (termasuk respons validasi 400 tanpa parameter), BUKAN bukti
 *   reaction berhasil menempel. deliveryVerified selalu false.
 * - Gateway hanya mengonfirmasi antrean diterima; jumlah reaction
 *   yang benar-benar tampil tidak dikarang.
 */

const { INTERNAL_MAX_QUANTITY, QUANTITY_MODE } = require('./reactionLimits');

const DEFAULT_MIN_INTERVAL_MS = 4000;
const DEFAULT_MAX_GATEWAYS = 4;
const DEFAULT_CONCURRENCY = 2;

let fetchImpl = (...args) => fetch(...args);
const gatewayQueues = new Map(); // id -> Promise chain (serial per gateway)
const gatewayLastCall = new Map(); // id -> timestamp
let berryCursor = 0;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function clampInt(value, fallback, min, max) {
  const n = Math.floor(Number(value));
  if (!Number.isFinite(n)) return fallback;
  return Math.min(max, Math.max(min, n));
}

function splitKeys(value) {
  if (Array.isArray(value)) return value.map(String).map((s) => s.trim()).filter(Boolean);
  return String(value || '')
    .split(/[\n,;]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

function resolveConfig(options = {}) {
  const keys = [
    ...splitKeys(options.reactionWaApiKeys),
    ...splitKeys(options.reactionWaApiKey),
    ...splitKeys(process.env.REACTIONWA_API_KEYS),
    ...splitKeys(process.env.REACTIONWA_API_KEY)
  ];
  return {
    reactionWaKeys: [...new Set(keys)],
    reactionWaOrigin: String(
      options.reactionWaOrigin || process.env.REACTIONWA_ORIGIN || ''
    ).trim(),
    senderName: String(
      options.senderName || process.env.REACTION_SENDER_NAME || 'D4Tech Experiment'
    ).trim().slice(0, 64),
    maxGateways: clampInt(
      options.maxGateways ?? process.env.REACTION_POOL_MAX_GATEWAYS,
      DEFAULT_MAX_GATEWAYS, 1, 4
    ),
    // Quantity bukan setting options/env/config: selalu maksimum gateway
    // dengan cap keamanan internal tetap.
    maxQuantity: INTERNAL_MAX_QUANTITY,
    quantityMode: QUANTITY_MODE,
    concurrency: clampInt(
      options.concurrency ?? process.env.REACTION_POOL_CONCURRENCY,
      DEFAULT_CONCURRENCY, 1, 4
    ),
    minIntervalMs: clampInt(
      options.minIntervalMs ?? process.env.REACTION_POOL_MIN_INTERVAL_MS,
      DEFAULT_MIN_INTERVAL_MS, 0, 60000
    ),
    timeoutMs: clampInt(options.timeoutMs, 30000, 1000, 120000)
  };
}

async function fetchTimed(url, options = {}, timeoutMs = 30000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(url, { ...options, signal: controller.signal });
    const text = await res.text();
    let json = null;
    try {
      json = JSON.parse(String(text).replace(/^\uFEFF/, '').trim());
    } catch {
      json = null;
    }
    return { ok: res.ok, status: res.status, headers: res.headers, text, json };
  } finally {
    clearTimeout(timer);
  }
}

/** Serialisasi + jeda minimum per gateway (rate limit sisi klien). */
function runRateLimited(gatewayId, minIntervalMs, fn) {
  const previous = gatewayQueues.get(gatewayId) || Promise.resolve();
  const run = previous.catch(() => {}).then(async () => {
    const last = gatewayLastCall.get(gatewayId) || 0;
    const wait = minIntervalMs - (Date.now() - last);
    if (wait > 0) await sleep(wait);
    gatewayLastCall.set(gatewayId, Date.now());
    return fn();
  });
  gatewayQueues.set(gatewayId, run.catch(() => {}));
  return run;
}

function messageOf(res, fallback) {
  const raw =
    res?.json?.result?.message ||
    res?.json?.message ||
    res?.json?.msg ||
    res?.json?.error ||
    fallback;
  return String(raw).slice(0, 240);
}

function successOf(res) {
  if (!res?.ok || !res.json) return false;
  const j = res.json;
  if (j.status === false || j.ok === false || j.success === false) return false;
  if (j.result && (j.result.success === false || j.result.status === false)) return false;
  return (
    j.success === true ||
    j.status === true ||
    j.status === 'success' ||
    j.ok === true ||
    j.result?.success === true ||
    j.result?.status === true ||
    // Beberapa gateway membalas objek hasil tanpa flag sukses eksplisit.
    Boolean(j.result && typeof j.result === 'object') ||
    Boolean(j.data && typeof j.data === 'object')
  );
}

function queueInfoOf(res) {
  const j = res?.json || {};
  const remaining = j.limit_remaining ?? j.quota?.remaining;
  if (j.usage_today !== undefined && j.limit !== undefined) {
    return `antrean diterima (pemakaian hari ini ${j.usage_today}/${j.limit})`;
  }
  const limit = j.limit ?? j.quota?.limit;
  if (remaining !== undefined && limit !== undefined) {
    return `antrean diterima (sisa kuota ${remaining}/${limit})`;
  }
  if (remaining !== undefined) return `antrean diterima (sisa kuota ${remaining})`;
  const succeeded = j.data?.succeeded;
  const requested = j.data?.requested;
  if (succeeded !== undefined && requested !== undefined) {
    return `antrean diterima (${succeeded}/${requested} sub-server)`;
  }
  return 'antrean diterima (belum terverifikasi tampil)';
}

function accepted(id, name, res) {
  return {
    gatewayId: id,
    gatewayName: name,
    externalOrderId: `${id.toUpperCase()}-${Date.now().toString(36).toUpperCase()}`,
    botsDispatched: null,
    reactionsSent: 0,
    deliveryVerified: false,
    queueInfo: queueInfoOf(res),
    clustersInfo: queueInfoOf(res),
    httpStatus: res.status,
    rawResponse: res.json
  };
}

async function callBerry(link, emojiInfo, cfg) {
  if (cfg.reactionWaKeys.length === 0) {
    throw new Error('Berry/ReactionWA belum terkonfigurasi: isi REACTIONWA_API_KEYS dengan key milik sendiri (jalur status tanpa key terbukti antrean semu, reaction tidak tampil).');
  }
  const reaction = emojiInfo.uniqueEmojis.slice(0, 5).join(',');
  const headers = {
    Accept: 'application/json',
    'Content-Type': 'application/json',
    'x-api-key': cfg.reactionWaKeys[berryCursor % cfg.reactionWaKeys.length]
  };
  if (cfg.reactionWaOrigin) {
    headers.Origin = cfg.reactionWaOrigin;
    headers.Referer = cfg.reactionWaOrigin.endsWith('/') ? cfg.reactionWaOrigin : `${cfg.reactionWaOrigin}/`;
  }
  const res = await fetchTimed(
    'https://api.reactionwa.online/api/v2/react',
    { method: 'POST', headers, body: JSON.stringify({ url: link, reaction }) },
    cfg.timeoutMs
  );
  if (!successOf(res)) {
    throw new Error(`ReactionWA HTTP ${res.status}: ${messageOf(res, 'ditolak gateway')}`);
  }
  if (cfg.reactionWaKeys.length > 0) berryCursor = (berryCursor + 1) % cfg.reactionWaKeys.length;
  return accepted('berry_vip', 'Berry / ReactionWA', res);
}

async function callNathan(link, emojiInfo, cfg) {
  const u = new URL('https://nathan-react-wa.vercel.app/api/rch');
  u.searchParams.set('url', link);
  u.searchParams.set('reaction', emojiInfo.uniqueEmojis.slice(0, 5).join(','));
  const res = await fetchTimed(
    u.toString(),
    { method: 'GET', headers: { Accept: 'application/json, text/plain, */*', Referer: 'https://nathan-react-wa.vercel.app/', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36' } },
    cfg.timeoutMs
  );
  if (!successOf(res)) {
    throw new Error(`Nathan HTTP ${res.status}: ${messageOf(res, 'ditolak gateway')}`);
  }
  return accepted('nexadev_vip', 'Nathan React WA', res);
}

async function callLeovan(link, emojiInfo, cfg) {
  // Kontrak persis klien situs Leovan saat ini: body {name,url,emojis}.
  const emojis = emojiInfo.uniqueEmojis.slice(0, 5).join(',');
  const res = await fetchTimed(
    'https://www.leovan.my.id/api/react',
    {
      method: 'POST',
      headers: {
        Accept: 'application/json, text/plain, */*',
        'Content-Type': 'application/json',
        Origin: 'https://www.leovan.my.id',
        Referer: 'https://www.leovan.my.id/',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
      },
      body: JSON.stringify({ name: cfg.senderName.slice(0, 40), url: link, emojis })
    },
    cfg.timeoutMs
  );
  const providers = res.json?.data?.providers;
  const succeeded = Number(
    res.json?.data?.succeeded ??
      (Array.isArray(providers) ? providers.filter((p) => p.ok).length : NaN)
  );
  if (successOf(res) && !(Array.isArray(providers) && providers.length > 0 && succeeded === 0)) {
    return accepted('leovan', 'Leovan Multi-Pool', res);
  }
  throw new Error(`Leovan HTTP ${res.status}: ${messageOf(res, 'ditolak gateway')}`);
}

async function callXiyu(link, emojiInfo, cfg) {
  const u = new URL('https://api-cloud.my.id/tools/rchv2');
  u.searchParams.set('link', link);
  u.searchParams.set('emoji', emojiInfo.uniqueEmojis.slice(0, 10).join(''));
  const res = await fetchTimed(
    u.toString(),
    { method: 'GET', headers: { Accept: 'application/json', 'User-Agent': 'XIYU-REACH-CHANNEL-WA/1.0' } },
    cfg.timeoutMs
  );
  if (!successOf(res)) {
    throw new Error(`API Cloud HTTP ${res.status}: ${messageOf(res, 'ditolak gateway')}`);
  }
  return accepted('xiyu_cloud', 'API Cloud RCHv2', res);
}

const GATEWAYS = [
  { id: 'berry_vip', name: 'Berry / ReactionWA', call: callBerry },
  { id: 'nexadev_vip', name: 'Nathan React WA', call: callNathan },
  { id: 'leovan', name: 'Leovan Multi-Pool', call: callLeovan },
  { id: 'xiyu_cloud', name: 'API Cloud RCHv2', call: callXiyu }
];

async function runWithConcurrency(items, concurrency, worker) {
  const results = new Array(items.length);
  let next = 0;
  async function lane() {
    while (next < items.length) {
      const index = next++;
      try {
        results[index] = { status: 'fulfilled', value: await worker(items[index]) };
      } catch (reason) {
        results[index] = { status: 'rejected', reason };
      }
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(concurrency, items.length) }, () => lane())
  );
  return results;
}

async function sendGatewayPoolReaction({ link, emojiInfo, options = {} }) {
  const cfg = resolveConfig(options);
  // emojiInfo.totalTarget/quantity apa pun diabaikan: selalu maksimum
  // gateway. Cap internal tidak dikirim sebagai setting ke gateway pool;
  // gateway menentukan jumlah akhirnya sendiri.

  let order = GATEWAYS;
  const preferred = String(options.preferredGateway || 'auto');
  if (preferred !== 'auto' && GATEWAYS.some((g) => g.id === preferred)) {
    order = [
      GATEWAYS.find((g) => g.id === preferred),
      ...GATEWAYS.filter((g) => g.id !== preferred)
    ];
  }
  // Berry hanya ikut bila key milik sendiri terkonfigurasi; tanpa key
  // ia TIDAK memakan slot fan-out (bug lama: slice 3 memotong API Cloud
  // yang terbukti mengirim 161 reaksi pada uji 2026-12-14). Untuk
  // melewati 161, pendekatan yang masuk akal adalah menambah pool akun
  // berbeda (Nathan/Leovan/Berry ber-key/Baileys sendiri), bukan
  // mengulang pool yang sama: 1 akun = 1 reaksi/postingan, pengiriman
  // ulang emoji sama dari pool sama tidak menambah akun unik, dan
  // mengganti emoji hanya memindahkan reaksi akun yang sama.
  const eligible = order.filter(
    (g) => g.id !== 'berry_vip' || cfg.reactionWaKeys.length > 0
  );
  const targets = eligible.slice(0, cfg.maxGateways);
  if (targets.length === 0) {
    throw new Error('Tidak ada gateway pool yang terkonfigurasi.');
  }

  const settled = await runWithConcurrency(targets, cfg.concurrency, (gateway) =>
    runRateLimited(gateway.id, cfg.minIntervalMs, () =>
      gateway.call(link, emojiInfo, cfg)
    )
  );
  const successes = settled.filter((s) => s.status === 'fulfilled').map((s) => s.value);
  const errors = settled
    .filter((s) => s.status === 'rejected')
    .map((s) => String(s.reason?.message || s.reason).slice(0, 240));

  if (successes.length === 0) {
    throw new Error(`Semua gateway pool gagal: ${errors.join(' | ')}`);
  }

  return {
    ok: true,
    mode: 'gateway_pool',
    gatewayId: successes.length > 1 ? 'multi_pool' : successes[0].gatewayId,
    gatewayName:
      successes.length > 1
        ? `${successes.length} gateway pool (${successes.map((s) => s.gatewayName).join(', ')})`
        : successes[0].gatewayName,
    externalOrderId: successes[0].externalOrderId,
    botsDispatched: null,
    // Gateway hanya mengonfirmasi antrean; jumlah tampil tidak dikarang.
    reactionsSent: 0,
    acceptedGateways: successes.length,
    attemptedGateways: targets.length,
    quantityMode: QUANTITY_MODE,
    quantityDeterminedBy: 'gateway',
    deliveryVerified: false,
    verification: 'gateway-queue-unverified',
    queueInfo:
      `antrean diterima ${successes.length}/${targets.length} gateway; ` +
      'jumlah maksimum ditentukan gateway',
    clustersInfo:
      `Antrean diterima oleh ${successes.length}/${targets.length} gateway pool ` +
      '(belum terverifikasi tampil)',
    gateways: successes.map((s) => ({
      id: s.gatewayId,
      name: s.gatewayName,
      info: s.queueInfo,
      httpStatus: s.httpStatus
    })),
    failedGateways: errors,
    rawResponse: { gateways: successes.map((s) => s.rawResponse), errors }
  };
}

async function probe(id, name, fn) {
  const started = Date.now();
  try {
    const result = await fn();
    return {
      id,
      name,
      online: Boolean(result.online),
      reachable: Boolean(result.reachable),
      configured: result.configured !== false,
      httpStatus: result.httpStatus ?? null,
      latencyMs: Date.now() - started,
      queueOnly: true,
      deliveryVerified: false,
      note: result.note
    };
  } catch (err) {
    return {
      id,
      name,
      online: false,
      reachable: false,
      configured: true,
      httpStatus: null,
      latencyMs: Date.now() - started,
      queueOnly: true,
      deliveryVerified: false,
      note: `Tidak terjangkau: ${String(err.message || err).slice(0, 160)}`
    };
  }
}

async function checkGatewayPoolHealth(options = {}) {
  const cfg = resolveConfig(options);
  const timeout = Math.min(cfg.timeoutMs, 10000);
  const checks = await Promise.all([
    probe('berry_vip', 'Berry / ReactionWA', async () => {
      // Probe TANPA parameter: validasi 400 = server hidup, tanpa mengirim.
      // JANGAN probe dengan url+reaction: itu benar-benar mengantrekan.
      const res = await fetchTimed(
        'https://api.reactionwa.online/api/v2/status',
        { headers: { Accept: 'application/json' } },
        timeout
      );
      const validation = [400, 401, 403, 422].includes(res.status);
      return {
        online: res.ok || validation,
        reachable: true,
        configured: cfg.reactionWaKeys.length > 0,
        httpStatus: res.status,
        note: validation
          ? `Endpoint hidup (validasi HTTP ${res.status} tanpa parameter); key ${cfg.reactionWaKeys.length ? 'terkonfigurasi' : 'BELUM ada — Berry dilewati, jalur status tanpa key terbukti tidak tampil'}; reaction belum terverifikasi tampil.`
          : `Endpoint merespons HTTP ${res.status}.`
      };
    }),
    probe('nexadev_vip', 'Nathan React WA', async () => {
      const res = await fetchTimed(
        'https://nathan-react-wa.vercel.app/',
        { headers: { Accept: 'text/html' } },
        timeout
      );
      const looksAlive = res.ok && /nat react|reaction/i.test(res.text);
      return {
        online: looksAlive,
        reachable: true,
        httpStatus: res.status,
        note: looksAlive
          ? 'Situs gateway hidup; endpoint reaction belum diuji kirim.'
          : `Situs merespons HTTP ${res.status}, tanda gateway tidak ditemukan.`
      };
    }),
    probe('leovan', 'Leovan Multi-Pool', async () => {
      // Probe kontrak persis dengan URL dummy: membedakan tutup (503)
      // dari hidup tanpa mengirim reaction ke postingan siapa pun.
      const res = await fetchTimed(
        'https://www.leovan.my.id/api/react',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Origin: 'https://www.leovan.my.id', Referer: 'https://www.leovan.my.id/' },
          body: JSON.stringify({ name: cfg.senderName.slice(0, 40), url: 'https://example.com', emojis: '🔥' })
        },
        timeout
      );
      const closed = res.status === 503;
      return {
        online: !closed && res.status !== 404,
        reachable: true,
        httpStatus: res.status,
        note: closed
          ? `Tools react Leovan TUTUP server-side (HTTP 503: ${messageOf(res, 'tutup')}).`
          : `Endpoint merespons HTTP ${res.status} pada probe dummy; reaction belum teruji tampil.`
      };
    }),
    probe('xiyu_cloud', 'API Cloud RCHv2', async () => {
      // Tanpa parameter: respons validasi membuktikan endpoint hidup
      // tanpa mengirim reaction apa pun.
      const res = await fetchTimed(
        'https://api-cloud.my.id/tools/rchv2',
        { headers: { Accept: 'application/json' } },
        timeout
      );
      const validation = [400, 401, 403, 422].includes(res.status);
      return {
        online: res.ok || validation,
        reachable: true,
        httpStatus: res.status,
        note: validation
          ? `Endpoint hidup (validasi HTTP ${res.status} tanpa parameter); reaction belum diuji kirim.`
          : res.ok
            ? 'Endpoint merespons; reaction belum diuji kirim.'
            : `Endpoint merespons HTTP ${res.status}.`
      };
    })
  ]);
  return {
    onlineCount: checks.filter((c) => c.online).length,
    reachableCount: checks.filter((c) => c.reachable).length,
    totalCount: checks.length,
    totalGateways: checks.length,
    gateways: checks,
    config: {
      maxGateways: cfg.maxGateways,
      quantityMode: QUANTITY_MODE,
      quantityDeterminedBy: 'gateway',
      concurrency: cfg.concurrency,
      minIntervalMs: cfg.minIntervalMs,
      reactionWaKeysConfigured: cfg.reactionWaKeys.length
    }
  };
}

module.exports = {
  GATEWAYS,
  resolveConfig,
  sendGatewayPoolReaction,
  checkGatewayPoolHealth,
  _setFetchForTest(fn) {
    fetchImpl = fn || ((...args) => fetch(...args));
  },
  _resetForTest() {
    gatewayQueues.clear();
    gatewayLastCall.clear();
    berryCursor = 0;
  }
};
