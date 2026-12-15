const test = require('node:test');
const assert = require('node:assert');
const engine = require('../src/freePool');
const store = require('../src/store');

test('cap 1 reaction dari akun sendiri, deliveryVerified jujur false', async () => {
  const calls = [];
  const order = [];
  engine._setSocketForTest({
    newsletterMetadata: async (type, code) => ({ id: '120363000000000000@newsletter' }),
    newsletterFollow: async (jid) => { order.push(['follow', jid]); },
    newsletterReactMessage: async (jid, postId, emoji) => { order.push(['react', jid, postId, emoji]); calls.push([jid, postId, emoji]); }
  });
  const res = await engine.sendOwnAccountReaction({
    link: 'https://whatsapp.com/channel/0029Vb6EHtR5Ui2gHMW9zX2x/141',
    reactions: [{ emoji: '🔥', quantity: 50 }, { emoji: '❤️', quantity: 50 }]
  });
  assert.equal(calls.length, 1);
  assert.equal(calls[0][1], '141');
  assert.equal(res.reactionsSent, 1);
  assert.equal(res.capped, true);
  assert.equal(res.quantityMode, 'gateway_max');
  assert.equal(res.deliveryVerified, false);
  assert.equal(order[0][0], 'follow');
  assert.equal(order[1][0], 'react');
  assert.equal(res.rawResponse.followed, true);
  engine._setSocketForTest(null);
});

test('health gabungan memuat 4 gateway pool + Baileys pendamping', async () => {
  const gateways = require('../src/reactionGateways');
  gateways._setFetchForTest(async () => { throw new Error('offline mock'); });
  try {
    const health = await engine.checkFreeGatewaysHealth();
    assert.equal(health.totalGateways, 5);
    assert.equal(health.gateways.every((g) => g.deliveryVerified === false), true);
    assert.equal(health.gateways.at(-1).id, 'baileys_own');
  } finally {
    gateways._setFetchForTest(null);
  }
});

test('secret provider tidak keluar plaintext', () => {
  const pub = store.sanitizeProvider({
    id: 'x', config: { apiKey: 'super-secret-value', apiUrl: 'https://example.com' }
  });
  assert.notEqual(pub.config.apiKey, 'super-secret-value');
  assert.equal(pub.config.apiKeySet, true);
  assert.equal(pub.config.apiUrl, 'https://example.com');
});

const gateways = require('../src/reactionGateways');

function mockResponse(status, json, text = '') {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => '', getSetCookie: () => [] },
    text: async () => text || JSON.stringify(json || {})
  };
}

test('pool gateway fan-out terkendali, quantity selalu maksimum gateway, Berry POST react dengan key', async () => {
  gateways._resetForTest();
  const calls = [];
  gateways._setFetchForTest(async (url, options = {}) => {
    calls.push(String(url));
    if (String(url).includes('api.reactionwa.online')) {
      return mockResponse(200, { success: true, usage_today: 1, limit: 50 });
    }
    if (String(url).includes('nathan-react-wa')) {
      return mockResponse(200, { status: true, limit_remaining: 9 });
    }
    if (String(url) === 'https://www.leovan.my.id/') {
      return mockResponse(200, null, '<html>REACTION EXECUTOR /api/react</html>');
    }
    if (String(url).includes('leovan.my.id/api/react')) {
      return mockResponse(200, { status: true, data: { succeeded: 2, requested: 3 } });
    }
    if (String(url).includes('api-cloud.my.id')) {
      return mockResponse(200, { status: true, quota: { remaining: 4, limit: 10 } });
    }
    throw new Error(`URL tak terduga: ${url}`);
  });
  try {
    const res = await engine.sendFreePoolReaction({
      link: 'https://whatsapp.com/channel/0029Vb6EHtR5Ui2gHMW9zX2x/141',
      // Quantity klien/options sengaja kecil: harus diabaikan, selalu maksimum gateway.
      reactions: [{ emoji: '🔥', quantity: 1 }],
      options: { maxGateways: 3, maxQuantity: 1, concurrency: 2, minIntervalMs: 0, reactionWaApiKey: 'test-key', reactionWaOrigin: 'https://example.com' }
    });
    assert.equal(res.mode, 'gateway_pool');
    assert.equal(res.acceptedGateways, 3);
    assert.equal(res.attemptedGateways, 3);
    assert.equal(res.quantityMode, 'gateway_max');
    assert.equal(res.quantityDeterminedBy, 'gateway');
    assert.equal('cappedQuantity' in res, false);
    assert.equal('requestedQuantity' in res, false);
    assert.equal(res.deliveryVerified, false);
    assert.equal(calls.some((u) => u === 'https://api.reactionwa.online/api/v2/react'), true);
    assert.equal(calls.some((u) => u.includes('api-cloud.my.id')), false);
  } finally {
    gateways._setFetchForTest(null);
    gateways._resetForTest();
  }
});

test('health pool jujur: Berry validasi 400 hidup tanpa kirim, Leovan tutup 503', async () => {
  gateways._resetForTest();
  gateways._setFetchForTest(async (url) => {
    const u = String(url);
    if (u.includes('api.reactionwa.online')) return mockResponse(400, { message: 'key required' });
    if (u.includes('nathan-react-wa')) return mockResponse(200, null, 'NAT REACT reaction');
    if (u.includes('leovan.my.id')) return mockResponse(503, { error: 'TOOLS REACT TUTUP DULU AKHH' });
    if (u.includes('api-cloud.my.id')) return mockResponse(400, { message: 'link required' });
    throw new Error(`URL tak terduga: ${u}`);
  });
  try {
    const health = await gateways.checkGatewayPoolHealth({ minIntervalMs: 0 });
    assert.equal(health.totalGateways, 4);
    const byId = Object.fromEntries(health.gateways.map((g) => [g.id, g]));
    assert.equal(byId.berry_vip.online, true);
    assert.equal(byId.berry_vip.reachable, true);
    assert.equal(byId.berry_vip.configured, false); // tanpa key: dilewati, bukan antrean semu
    assert.equal(byId.nexadev_vip.online, true);
    assert.equal(byId.leovan.online, false);
    assert.equal(byId.xiyu_cloud.online, true);
    assert.equal(health.gateways.every((g) => g.deliveryVerified === false), true);
  } finally {
    gateways._setFetchForTest(null);
    gateways._resetForTest();
  }
});


test('quantity bukan setting UI/API dan campaign selalu maksimum gateway', async () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const root = path.join(__dirname, '..');
  const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
  const server = fs.readFileSync(path.join(root, 'server.js'), 'utf8');
  assert.equal(html.includes('qtyPerEmoji'), false);
  assert.match(html, /Jumlah: <strong>Maksimum gateway<\/strong>/);
  assert.match(html, /jumlah akhir ditentukan gateway\/provider/);
  assert.equal(app.includes('qtyPerEmoji'), false);
  assert.match(server, /Quantity bukan setting API: abaikan nilai klien/);

  const runner = require('../src/runner');
  const original = {
    getProvider: store.getProvider,
    getActiveProvider: store.getActiveProvider,
    addCampaign: store.addCampaign,
    getCampaign: store.getCampaign,
    addLog: store.addLog,
    save: store.save
  };
  let captured = null;
  gateways._resetForTest();
  gateways._setFetchForTest(async (url) => {
    const u = String(url);
    if (u.includes('api.reactionwa.online')) return mockResponse(200, { success: true });
    if (u.includes('nathan-react-wa')) return mockResponse(200, { status: true });
    if (u.includes('leovan.my.id')) return mockResponse(200, { status: true, data: { succeeded: 1, requested: 1 } });
    if (u.includes('api-cloud.my.id')) return mockResponse(200, { status: true });
    throw new Error(`URL tak terduga: ${u}`);
  });
  try {
    const provider = {
      id: 'prov_free_pool', name: 'Pool', type: 'free_pool', currency: 'IDR',
      config: { mode: 'pool', maxGateways: 3, concurrency: 2, minIntervalMs: 0, maxQuantity: 1, reactionWaApiKey: 'test-key' }
    };
    store.getProvider = () => provider;
    store.getActiveProvider = () => provider;
    store.addCampaign = (campaign) => { captured = campaign; return campaign; };
    store.getCampaign = () => captured;
    store.addLog = (entry) => entry;
    store.save = () => {};
    const campaign = await runner.createAndStartCampaign({
      providerId: provider.id,
      links: [{ normalizedUrl: 'https://whatsapp.com/channel/0029Vb6EHtR5Ui2gHMW9zX2x/141', channelCode: '0029Vb6EHtR5Ui2gHMW9zX2x', postId: '141' }],
      reactions: [{ emoji: '🔥', quantity: 1 }],
      pacing: { delayMs: 150 },
      awaitCompletion: true
    });
    assert.equal(campaign.quantityMode, 'gateway_max');
    assert.equal(campaign.quantityDeterminedBy, 'gateway');
    assert.equal(campaign.reactionsSummary[0].quantity, 100);
    assert.equal(campaign.subOrders[0].quantity, 100);
    assert.equal(campaign.status, 'completed');
  } finally {
    Object.assign(store, original);
    gateways._setFetchForTest(null);
    gateways._resetForTest();
  }
});

test('fitur vote polling dibatalkan: tidak ada UI/API/kode aktif', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const root = path.join(__dirname, '..');
  const html = fs.readFileSync(path.join(root, 'public/index.html'), 'utf8');
  const app = fs.readFileSync(path.join(root, 'public/app.js'), 'utf8');
  const server = fs.readFileSync(path.join(root, 'server.js'), 'utf8');
  const readme = fs.readFileSync(path.join(root, 'README.md'), 'utf8');
  assert.equal(html.includes('pollVoteForm'), false);
  assert.equal(app.includes('/api/poll/vote'), false);
  assert.equal(server.includes('/api/poll/vote'), false);
  assert.equal(fs.existsSync(path.join(root, 'src/pollVote.js')), false);
  assert.equal(typeof engine.sendPollVote, 'undefined');
  assert.match(readme, /DIBATALKAN pemilik 2026-12-15/);
});

test('Berry tanpa key tidak memakan slot: API Cloud tetap ikut fan-out', async () => {
  gateways._resetForTest();
  const calls = [];
  gateways._setFetchForTest(async (url) => {
    const u = String(url);
    calls.push(u);
    if (u.includes('api.reactionwa.online')) throw new Error('Berry tidak boleh dipanggil tanpa key');
    if (u.includes('nathan-react-wa')) return mockResponse(200, { status: true });
    if (u.includes('leovan.my.id')) return mockResponse(503, { error: 'tutup' });
    if (u.includes('api-cloud.my.id')) return mockResponse(200, { status: true, data: { total: 162, sukses: 162 } });
    throw new Error(`URL tak terduga: ${u}`);
  });
  try {
    const res = await engine.sendFreePoolReaction({
      link: 'https://whatsapp.com/channel/0029Vb6EHtR5Ui2gHMW9zX2x/141',
      reactions: [{ emoji: '🔥' }],
      options: { concurrency: 2, minIntervalMs: 0 }
    });
    assert.equal(calls.some((u) => u.includes('api-cloud.my.id')), true);
    assert.equal(calls.some((u) => u.includes('nathan-react-wa')), true);
    assert.equal(res.acceptedGateways, 2);
    assert.equal(res.attemptedGateways, 3);
  } finally {
    gateways._setFetchForTest(null);
    gateways._resetForTest();
  }
});
