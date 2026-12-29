export const CACHE_KEYS = {
  me: "wm_me",
  profile: "wm_profile",
  org: "wm_org",
  employees: "wm_employees",
};

export function readCache(key) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function writeCache(key, value) {
  try {
    if (value === null || value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Ignore storage quota or private-mode errors
  }
}

export function clearAppCache() {
  for (const key of Object.values(CACHE_KEYS)) {
    writeCache(key, null);
  }
}
