"""Minimal read-only Substrate client for Bittensor (finney), standard library only.
Implements xxhash64/twox128 storage keys, SCALE decoders and ss58 encoding from the Substrate specification.
Polite by default: at most one RPC call per second (PAYLENS_MIN_INTERVAL), batched storage reads."""
import hashlib, json, os, struct, time, urllib.request, urllib.error

DEFAULT_RPCS = [
    "https://bittensor-finney.api.onfinality.io/public",
    "https://entrypoint-finney.opentensor.ai:443",
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MIN_INTERVAL = float(os.environ.get("PAYLENS_MIN_INTERVAL", "1.0"))
RAO = 1e9
BLOCKS_PER_DAY = 7200
MECH_STRIDE = 4096  # storage index offset of mechanism 1 (netuid + 4096*mech)

# ---------- xxhash64 / twox128 (pure python) ----------
P1, P2, P3, P4, P5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261
M64 = (1 << 64) - 1
def _rotl(x, r): return ((x << r) | (x >> (64 - r))) & M64
def _round(acc, inp):
    acc = (acc + inp * P2) & M64; acc = _rotl(acc, 31); return (acc * P1) & M64
def _merge(acc, val):
    val = _round(0, val); acc ^= val; return (acc * P1 + P4) & M64
def xxh64(data, seed=0):
    n = len(data); i = 0
    if n >= 32:
        v1 = (seed + P1 + P2) & M64; v2 = (seed + P2) & M64; v3 = seed & M64; v4 = (seed - P1) & M64
        while i + 32 <= n:
            v1 = _round(v1, struct.unpack_from("<Q", data, i)[0]); v2 = _round(v2, struct.unpack_from("<Q", data, i + 8)[0])
            v3 = _round(v3, struct.unpack_from("<Q", data, i + 16)[0]); v4 = _round(v4, struct.unpack_from("<Q", data, i + 24)[0]); i += 32
        h = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & M64
        for v in (v1, v2, v3, v4): h = _merge(h, v)
    else:
        h = (seed + P5) & M64
    h = (h + n) & M64
    while i + 8 <= n:
        k = _round(0, struct.unpack_from("<Q", data, i)[0]); h ^= k; h = (_rotl(h, 27) * P1 + P4) & M64; i += 8
    if i + 4 <= n:
        h ^= (struct.unpack_from("<I", data, i)[0] * P1) & M64; h = (_rotl(h, 23) * P2 + P3) & M64; i += 4
    while i < n:
        h ^= (data[i] * P5) & M64; h = (_rotl(h, 11) * P1) & M64; i += 1
    h ^= h >> 33; h = (h * P2) & M64; h ^= h >> 29; h = (h * P3) & M64; h ^= h >> 32
    return h
def twox128(s):
    b = s.encode(); return struct.pack("<Q", xxh64(b, 0)) + struct.pack("<Q", xxh64(b, 1))
assert twox128("System").hex() == "26aa394eea5630e07c48ae0c9558cef7"  # known Substrate constant

PALLET = twox128("SubtensorModule")
def key(item, *parts): return "0x" + (PALLET + twox128(item) + b"".join(parts)).hex()
def u16(n): return struct.pack("<H", n)
def b2c(b): return hashlib.blake2b(b, digest_size=16).digest() + b  # Blake2_128Concat
TIMESTAMP_KEY = "0x" + (twox128("Timestamp") + twox128("Now")).hex()

# ---------- SCALE decoders ----------
def h2b(h): return bytes.fromhex(h[2:]) if h else b""
def compact(b, i):
    m = b[i] & 3
    if m == 0: return b[i] >> 2, i + 1
    if m == 1: return (b[i] | b[i + 1] << 8) >> 2, i + 2
    if m == 2: return struct.unpack_from("<I", b, i)[0] >> 2, i + 4
    ln = (b[i] >> 2) + 4; return int.from_bytes(b[i + 1:i + 1 + ln], "little"), i + 1 + ln
def dec_uint(h, size):
    b = h2b(h); return int.from_bytes(b[:size], "little") if len(b) >= size else None
def dec_vec(h, fmt, size):
    b = h2b(h)
    if not b: return []
    n, i = compact(b, 0)
    return [struct.unpack_from(fmt, b, i + k * size)[0] for k in range(n)]
def dec_bool_vec(h):
    b = h2b(h)
    if not b: return []
    n, i = compact(b, 0)
    return [bool(x) for x in b[i:i + n]]
def dec_identity(h):
    b = h2b(h)
    if not b: return {}
    names = ["name", "github", "contact", "url", "logo", "discord", "description", "additional"]
    out = {}; i = 0
    try:
        for nm in names:
            n, i = compact(b, i); out[nm] = b[i:i + n].decode("utf-8", "replace"); i += n
    except Exception:
        pass
    return out
ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
def ss58(pub, prefix=42):
    data = bytes([prefix]) + pub
    chk = hashlib.blake2b(b"SS58PRE" + data, digest_size=64).digest()[:2]
    n = int.from_bytes(data + chk, "big"); s = ""
    while n:
        n, r = divmod(n, 58); s = ALPH[r] + s
    return s
def acct(h):
    b = h2b(h); return ss58(b[:32]) if len(b) >= 32 else None

# ---------- RPC ----------
class Client:
    def __init__(self, url=None, min_interval=MIN_INTERVAL, log=print):
        self.urls = [url] if url else list(DEFAULT_RPCS)
        self.url = self.urls[0]
        self.min_interval = min_interval
        self.last = 0.0
        self.calls = 0
        self.log = log

    def rpc(self, method, params):
        tries = 0
        while True:
            wait = self.min_interval - (time.time() - self.last)
            if wait > 0: time.sleep(wait)
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            req = urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json", "User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    j = json.loads(r.read())
                self.last = time.time(); self.calls += 1
                if "error" in j: raise RuntimeError(j["error"])
                return j["result"]
            except (urllib.error.URLError, TimeoutError, RuntimeError, json.JSONDecodeError, ConnectionError) as e:
                self.last = time.time(); tries += 1
                if tries >= 6: raise
                if tries == 3 and len(self.urls) > 1:  # fall back to the next public endpoint
                    self.url = self.urls[(self.urls.index(self.url) + 1) % len(self.urls)]
                    self.log(f"  switching RPC endpoint to {self.url}")
                time.sleep(3 * tries)

    def get_many(self, keys, at, chunk=500):
        out = {}
        for i in range(0, len(keys), chunk):
            for blk in self.rpc("state_queryStorageAt", [keys[i:i + chunk], at]):
                for k, v in blk["changes"]: out[k] = v
        return out

    def head(self):
        h = self.rpc("chain_getFinalizedHead", [])
        hdr = self.rpc("chain_getHeader", [h])
        return int(hdr["number"], 16), h

    def block_hash(self, n): return self.rpc("chain_getBlockHash", [n])
    def timestamp(self, bh): return dec_uint(self.rpc("state_getStorage", [TIMESTAMP_KEY, bh]), 8) / 1000
