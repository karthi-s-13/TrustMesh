const USER_KEY = "tm_console_user";
const TOKEN_KEY = "tm_console_token";
const KEYS_KEY = "tm_console_api_keys";

export function getUser() {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setSession(user, token) {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearSession() {
  localStorage.removeItem(USER_KEY);
  localStorage.removeItem(TOKEN_KEY);
}

export function listLocalKeys() {
  try {
    return JSON.parse(localStorage.getItem(KEYS_KEY) || "[]");
  } catch {
    return [];
  }
}

export function saveLocalKeys(keys) {
  localStorage.setItem(KEYS_KEY, JSON.stringify(keys));
}

export function createLocalKey(label = "Default") {
  const raw = `tm_${cryptoRandom(24)}`;
  const row = {
    id: cryptoRandom(8),
    label,
    prefix: raw.slice(0, 10),
    hint: raw.slice(-4),
    created_at: new Date().toISOString(),
    revoked: false,
    _plaintext_once: raw,
  };
  const keys = listLocalKeys();
  keys.unshift({
    id: row.id,
    label: row.label,
    prefix: row.prefix,
    hint: row.hint,
    created_at: row.created_at,
    revoked: false,
  });
  saveLocalKeys(keys);
  return row;
}

export function revokeLocalKey(id) {
  const keys = listLocalKeys().map((k) =>
    k.id === id ? { ...k, revoked: true } : k,
  );
  saveLocalKeys(keys);
  return keys;
}

function cryptoRandom(n) {
  const alphabet = "abcdefghijklmnopqrstuvwxyz0123456789";
  const bytes = new Uint8Array(n);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => alphabet[b % alphabet.length]).join("");
}
