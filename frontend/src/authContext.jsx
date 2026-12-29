import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest } from "./api/client";
import { useRoutes } from "./routesContext";
import { CACHE_KEYS, clearAppCache, readCache, writeCache } from "./utils/cache";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const routes = useRoutes();
  const [me, setMe] = useState(() => readCache(CACHE_KEYS.me));
  const [checking, setChecking] = useState(() => readCache(CACHE_KEYS.me) === null);
  const [profile, setProfile] = useState(() => readCache(CACHE_KEYS.profile));
  const [profileLoading, setProfileLoading] = useState(false);

  const setMeBoth = useCallback((val) => {
    setMe((prev) => {
      const next = typeof val === "function" ? val(prev) : val;
      writeCache(CACHE_KEYS.me, next);
      return next;
    });
  }, []);

  const setProfileBoth = useCallback((val) => {
    setProfile((prev) => {
      const next = typeof val === "function" ? val(prev) : val;
      writeCache(CACHE_KEYS.profile, next);
      return next;
    });
  }, []);

  const clearAuth = useCallback(() => {
    clearAppCache();
    setMe(null);
    setProfile(null);
    setChecking(false);
    setProfileLoading(false);
  }, []);

  const refreshMe = useCallback(async () => {
    try {
      const data = await apiRequest(routes.api_me);
      setMeBoth(data);
      return data;
    } catch {
      clearAuth();
      return null;
    } finally {
      setChecking(false);
    }
  }, [routes.api_me, setMeBoth, clearAuth]);

  // Verify session in background on app boot (instant render from localStorage if cached)
  useEffect(() => {
    let active = true;
    apiRequest(routes.api_me)
      .then((data) => {
        if (active) setMeBoth(data);
      })
      .catch(() => {
        if (active) clearAuth();
      })
      .finally(() => {
        if (active) setChecking(false);
      });
    return () => {
      active = false;
    };
  }, [routes.api_me, setMeBoth, clearAuth]);

  const loadProfile = useCallback(
    async ({ force = false } = {}) => {
      if (profile && !force) return profile;
      setProfileLoading(true);
      try {
        const data = await apiRequest(routes.api_user_profile || routes.api_update_profile);
        setProfileBoth(data);
        return data;
      } catch (err) {
        if (err.status === 401) clearAuth();
        throw err;
      } finally {
        setProfileLoading(false);
      }
    },
    [profile, routes.api_user_profile, routes.api_update_profile, setProfileBoth, clearAuth]
  );

  const updateProfileCache = useCallback(
    (patch) => {
      setProfileBoth((prev) => (prev ? { ...prev, ...patch } : prev));
      if (patch && ("name" in patch || "role" in patch || "email" in patch)) {
        setMeBoth((prev) =>
          prev
            ? {
                ...prev,
                ...("name" in patch ? { name: patch.name } : {}),
                ...("role" in patch ? { role: patch.role } : {}),
                ...("email" in patch ? { email: patch.email } : {}),
              }
            : prev
        );
      }
    },
    [setProfileBoth, setMeBoth]
  );

  return (
    <AuthContext.Provider
      value={{
        me,
        checking,
        refreshMe,
        clearAuth,
        profile,
        profileLoading,
        loadProfile,
        updateProfileCache,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
