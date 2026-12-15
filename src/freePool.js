/**
 * Reaction Saluran WhatsApp — lingkungan eksperimen perangkat sendiri.
 *
 * Mode utama: pool gateway (Berry/ReactionWA, Nathan, Leovan, API Cloud)
 * di src/reactionGateways.js, sesuai daftar dan persetujuan eksplisit
 * pemilik aplikasi. Key ReactionWA hanya dari env/config admin.
 *
 * Mode pendamping: Baileys (WhiskeySockets/Baileys, lisensi MIT, gratis,
 * open source), dimuat opsional/lazy, 1 akun sendiri = 1 reaction.
 *
 * Konsekuensi jujur dari desain ini:
 * - Quantity bukan setting pengguna: campaign selalu maksimum gateway.
 *   1 akun WhatsApp yang di-pair tetap tepat 1 reaction per postingan.
 * - Sesi pairing (WA_AUTH_DIR) setara kredensial login: hanya untuk
 *   perangkat/server sendiri, jangan commit, jangan bagikan.
 * - Di serverless (Vercel) filesystem ephemeral: sesi pairing akan hilang
 *   saat cold start. Mode ini ditujukan untuk self-host/perangkat sendiri.
 * - deliveryVerified selalu false: Baileys mengonfirmasi stanza terkirim,
 *   bukan membuktikan reaction tampil. Kami tidak mengarang verifikasi.
 *
 * Baileys tidak dibundel sebagai dependensi wajib. Pasang sendiri setelah
 * meninjau paket resminya:  npm install @whiskeysockets/baileys
 * Tanpa paket itu, fitur reaction melaporkan "belum terpasang" secara jujur
 * dan tool lain tetap jalan.
 */

const fs = require('fs');
const path = require('path');
const { INTERNAL_MAX_QUANTITY, QUANTITY_MODE } = require('./reactionLimits');
const {
  sendGatewayPoolReaction,
  checkGatewayPoolHealth,
  resolveConfig: resolvePoolConfig
} = require('./reactionGateways');

const AUTH_DIR =
  process.env.WA_AUTH_DIR || path.join(__dirname, '..', 'data', 'wa-auth');
const IS_SERVERLESS = Boolean(
  process.env.VERCEL || process.env.AWS_LAMBDA_FUNCTION_NAME
);

let sock = null;
let saveCredsFn = null;
let connectingPromise = null;
let connectionState = 'closed'; // closed|connecting|open|logged_out
let lastError = null;
let testSocket = null;

function isBaileysInstalled() {
  try {
    return fs.existsSync(
      path.join(
        __dirname,
        '..',
        'node_modules',
        '@whiskeysockets',
        'baileys',
        'package.json'
      )
    );
  } catch {
    return false;
  }
}

function hasSession() {
  try {
    return fs.existsSync(path.join(AUTH_DIR, 'creds.json'));
  } catch {
    return false;
  }
}

function buildEmojiPayload(reactions = []) {
  // Quantity klien/config diabaikan sepenuhnya: selalu maksimum gateway.
  const sorted = [...reactions].filter((r) => r.emoji);
  const uniqueEmojis = [];
  for (const r of sorted) {
    if (!uniqueEmojis.includes(r.emoji)) uniqueEmojis.push(r.emoji);
  }
  return {
    sorted,
    uniqueEmojis: uniqueEmojis.length > 0 ? uniqueEmojis : ['🔥'],
    weightedEmojis: uniqueEmojis.slice(0, 5),
    quantityMode: QUANTITY_MODE,
    // Cap internal hanya untuk provider berparameter quantity; gateway
    // pool menentukan jumlah akhirnya sendiri.
    totalTarget: INTERNAL_MAX_QUANTITY
  };
}

async function loadBaileys() {
  try {
    // Dynamic import: bekerja untuk paket ESM maupun CJS, dan kegagalan
    // muat tidak menjatuhkan seluruh aplikasi.
    return await import('@whiskeysockets/baileys');
  } catch (err) {
    const e = new Error(
      'Paket Baileys belum terpasang. Jalankan: npm install @whiskeysockets/baileys ' +
        '(paket resmi WhiskeySockets, lisensi MIT), lalu pair akun sendiri.'
    );
    e.code = 'BAILEYS_NOT_INSTALLED';
    e.cause = err;
    throw e;
  }
}

function waitForOpen(timeoutMs) {
  if (connectionState === 'open' && sock) return Promise.resolve(sock);
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const timer = setInterval(() => {
      if (connectionState === 'open' && sock) {
        clearInterval(timer);
        resolve(sock);
      } else if (connectionState === 'logged_out') {
        clearInterval(timer);
        reject(
          new Error(
            'Sesi WhatsApp ter-logout. Pair ulang akun sendiri untuk melanjutkan.'
          )
        );
      } else if (Date.now() - started > timeoutMs) {
        clearInterval(timer);
        reject(
          new Error(
            hasSession()
              ? 'Koneksi WhatsApp belum terbuka (timeout). Periksa jaringan/perangkat.'
              : 'Akun WhatsApp belum di-pair. Pair akun sendiri dulu (endpoint admin /api/reaction/pair).'
          )
        );
      }
    }, 250);
  });
}

async function ensureSocket({ timeoutMs = 30000 } = {}) {
  if (testSocket) return testSocket;
  if (sock && connectionState === 'open') return sock;
  if (!connectingPromise) {
    connectingPromise = (async () => {
      const baileys = await loadBaileys();
      const makeWASocket = baileys.default || baileys.makeWASocket;
      const { useMultiFileAuthState, DisconnectReason } = baileys;
      if (!makeWASocket || !useMultiFileAuthState) {
        throw new Error('Versi Baileys terpasang tidak menyediakan API yang dibutuhkan.');
      }
      fs.mkdirSync(AUTH_DIR, { recursive: true });
      const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
      saveCredsFn = saveCreds;
      connectionState = 'connecting';
      sock = makeWASocket({
        auth: state,
        printQRInTerminal: false,
        markOnlineOnConnect: false,
        syncFullHistory: false
      });
      sock.ev.on('creds.update', () => {
        Promise.resolve(saveCredsFn && saveCredsFn()).catch(() => {});
      });
      sock.ev.on('connection.update', (update) => {
        const { connection, lastDisconnect } = update || {};
        if (connection === 'open') {
          connectionState = 'open';
          lastError = null;
        } else if (connection === 'close') {
          const statusCode =
            lastDisconnect?.error?.output?.statusCode ??
            lastDisconnect?.error?.statusCode;
          const loggedOut =
            DisconnectReason && statusCode === DisconnectReason.loggedOut;
          connectionState = loggedOut ? 'logged_out' : 'closed';
          lastError = lastDisconnect?.error?.message || 'koneksi tertutup';
          sock = null;
          connectingPromise = null;
        }
      });
      return sock;
    })().catch((err) => {
      connectingPromise = null;
      connectionState = 'closed';
      lastError = err.message;
      throw err;
    });
  }
  await connectingPromise;
  return waitForOpen(timeoutMs);
}

/**
 * Minta kode pairing untuk nomor sendiri. Kode dimasukkan di WhatsApp:
 * Perangkat tertaut → Tautkan dengan nomor telepon.
 * Hanya boleh dipanggil dari endpoint admin.
 */
async function requestOwnPairingCode(phone) {
  const digits = String(phone || '').replace(/\D/g, '');
  if (!/^\d{8,15}$/.test(digits)) {
    throw new Error('Nomor harus format internasional tanpa + (8-15 digit).');
  }
  if (testSocket) throw new Error('Mode uji: pairing dinonaktifkan.');
  // Buat socket tanpa menunggu open (pairing terjadi sebelum open).
  if (!sock) {
    const baileys = await loadBaileys();
    const makeWASocket = baileys.default || baileys.makeWASocket;
    const { useMultiFileAuthState } = baileys;
    fs.mkdirSync(AUTH_DIR, { recursive: true });
    const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
    saveCredsFn = saveCreds;
    if (state.creds?.registered) {
      throw new Error('Akun sudah ter-pair. Hapus sesi dulu bila ingin pair ulang.');
    }
    connectionState = 'connecting';
    sock = makeWASocket({
      auth: state,
      printQRInTerminal: false,
      markOnlineOnConnect: false,
      syncFullHistory: false
    });
    sock.ev.on('creds.update', () => {
      Promise.resolve(saveCredsFn && saveCredsFn()).catch(() => {});
    });
    sock.ev.on('connection.update', (update) => {
      if (update?.connection === 'open') connectionState = 'open';
      if (update?.connection === 'close') {
        connectionState = 'closed';
        sock = null;
        connectingPromise = null;
      }
    });
    // Beri waktu socket siap sebelum meminta kode.
    await new Promise((r) => setTimeout(r, 1500));
  }
  if (typeof sock.requestPairingCode !== 'function') {
    throw new Error('Versi Baileys terpasang tidak mendukung pairing code.');
  }
  const code = await sock.requestPairingCode(digits);
  return { pairingCode: code, note: 'Masukkan kode ini di WhatsApp → Perangkat tertaut.' };
}

function getReactionEngineStatus() {
  const installed = isBaileysInstalled();
  const paired = hasSession();
  const connected = connectionState === 'open' && Boolean(sock || testSocket);
  let note;
  if (!installed) note = 'Baileys belum terpasang (npm install @whiskeysockets/baileys).';
  else if (!paired) note = 'Baileys terpasang, akun sendiri belum di-pair.';
  else if (connected) note = 'Terhubung sebagai akun sendiri. 1 akun = 1 reaction/postingan.';
  else note = `Sesi ada, koneksi: ${connectionState}${lastError ? ` (${lastError})` : ''}.`;
  if (IS_SERVERLESS) {
    note += ' Peringatan: serverless ephemeral, sesi pairing tidak persisten.';
  }
  const poolCfg = resolvePoolConfig();
  return {
    engine: 'gateway_pool_primary+baileys_companion',
    pool: {
      maxGateways: poolCfg.maxGateways,
      quantityMode: QUANTITY_MODE,
      quantityDeterminedBy: 'gateway',
      concurrency: poolCfg.concurrency,
      minIntervalMs: poolCfg.minIntervalMs,
      reactionWaKeysConfigured: poolCfg.reactionWaKeys.length
    },
    license: 'MIT',
    installed,
    paired,
    connected,
    state: connectionState,
    serverless: IS_SERVERLESS,
    quantityMode: QUANTITY_MODE,
    quantityDeterminedBy: 'gateway',
    ownAccountMaxReactionsPerPost: 1,
    deliveryVerified: false,
    note
  };
}

async function checkFreeGatewaysHealth(options = {}) {
  const pool = await checkGatewayPoolHealth(options);
  let status = getReactionEngineStatus();
  if (status.installed && status.paired && !status.connected && !testSocket) {
    try {
      await ensureSocket({ timeoutMs: 8000 });
    } catch {
      // status di bawah melaporkan kegagalan apa adanya
    }
    status = getReactionEngineStatus();
  }
  const ownOnline = status.connected;
  const gateways = [
    ...pool.gateways,
    {
      id: 'baileys_own',
      name: 'Akun Sendiri (Baileys, pendamping)',
      online: ownOnline,
      reachable: ownOnline,
      configured: status.installed && status.paired,
      note: status.note,
      queueOnly: false,
      deliveryVerified: false,
      installed: status.installed,
      paired: status.paired,
      state: status.state
    }
  ];
  return {
    onlineCount: gateways.filter((g) => g.online).length,
    reachableCount: gateways.filter((g) => g.reachable).length,
    totalCount: gateways.length,
    totalGateways: gateways.length,
    gateways,
    config: pool.config
  };
}

const CHANNEL_POST_REGEX =
  /whatsapp\.com\/channel\/([A-Za-z0-9_-]{6,64})\/(\d+)/i;

async function sendOwnAccountReaction({ link, reactions, timeoutMs = 30000 }) {
  const match = String(link || '').match(CHANNEL_POST_REGEX);
  if (!match) {
    throw new Error('Link postingan saluran tidak valid.');
  }
  const [, channelCode, postId] = match;
  const emojiInfo = buildEmojiPayload(reactions);
  const emoji = emojiInfo.uniqueEmojis[0];

  const socket = await ensureSocket({ timeoutMs });
  if (typeof socket.newsletterMetadata !== 'function' ||
      typeof socket.newsletterReactMessage !== 'function') {
    throw new Error('Versi Baileys terpasang tidak mendukung reaction saluran.');
  }
  const metadata = await socket.newsletterMetadata('invite', channelCode);
  const jid = metadata?.id;
  if (!jid || !String(jid).endsWith('@newsletter')) {
    throw new Error('Saluran tidak ditemukan dari kode undangan tersebut.');
  }
  // Reaction saluran adalah interaksi pengikut: akun yang belum follow
  // berisiko reaction-nya tidak dihitung/ditampilkan. Follow dulu
  // (best-effort; kegagalan follow dilaporkan, bukan disembunyikan),
  // baru react dengan serverId numerik dari ekor link postingan.
  let followed = false;
  let followError = null;
  if (typeof socket.newsletterFollow === 'function') {
    try {
      await socket.newsletterFollow(jid);
      followed = true;
    } catch (err) {
      followError = String(err.message || err).slice(0, 160);
    }
  }
  await socket.newsletterReactMessage(jid, postId, emoji);

  return {
    ok: true,
    gatewayId: 'baileys_own',
    gatewayName: 'Akun Sendiri (Baileys, open source MIT)',
    externalOrderId: `OWN-${Date.now().toString(36).toUpperCase()}`,
    botsDispatched: null,
    accountsUsed: 1,
    reactionsSent: 1,
    quantityMode: QUANTITY_MODE,
    capped: true,
    mode: 'own_account',
    // Stanza terkirim ≠ terbukti tampil. Tidak diklaim terverifikasi.
    deliveryVerified: false,
    verification: 'stanza-sent-unverified',
    queueInfo: 'mode maksimum gateway; akun sendiri mengirim 1 reaction (1 akun = 1 reaction)',
    clustersInfo: 'Reaction dikirim dari akun sendiri (belum terverifikasi tampil)',
    gateways: [{ id: 'baileys_own', name: 'Akun Sendiri (Baileys)', info: emoji }],
    failedGateways: [],
    rawResponse: { channelJid: jid, postId, emoji, reactionsSent: 1, followed, followError }
  };
}

/**
 * Mode utama pool gateway; Baileys pendamping/fallback opsional.
 * options.mode: 'pool' (default) | 'own'
 * options.fallbackOwn: true = bila semua gateway gagal dan akun
 * sendiri terhubung, kirim 1 reaction dari akun sendiri.
 */
async function sendFreePoolReaction({
  link,
  reactions,
  timeoutMs = 30000,
  options = {}
}) {
  const match = String(link || '').match(CHANNEL_POST_REGEX);
  if (!match) throw new Error('Link postingan saluran tidak valid.');
  const mode = String(options.mode || process.env.REACTION_MODE || 'pool');
  if (mode === 'own') {
    return sendOwnAccountReaction({ link, reactions, timeoutMs });
  }
  const emojiInfo = buildEmojiPayload(reactions);
  try {
    return await sendGatewayPoolReaction({
      link,
      emojiInfo,
      options: { ...options, timeoutMs }
    });
  } catch (poolErr) {
    const fallbackOwn =
      options.fallbackOwn === true ||
      String(process.env.REACTION_FALLBACK_OWN || '') === '1';
    if (!fallbackOwn) throw poolErr;
    const own = await sendOwnAccountReaction({ link, reactions, timeoutMs });
    return {
      ...own,
      queueInfo: `${own.queueInfo}; fallback setelah pool gagal`,
      failedGateways: [String(poolErr.message || poolErr).slice(0, 240)]
    };
  }
}


module.exports = {
  sendFreePoolReaction,
  sendOwnAccountReaction,
  checkFreeGatewaysHealth,
  buildEmojiPayload,
  getReactionEngineStatus,
  requestOwnPairingCode,
  // Hanya untuk unit test offline (stub socket, tanpa menyentuh WhatsApp).
  _setSocketForTest(socket) {
    testSocket = socket;
    connectionState = socket ? 'open' : 'closed';
  }
};
