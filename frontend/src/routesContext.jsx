import { createContext, useContext, useEffect, useState } from "react";
import { apiRequest } from "./api/client";
import { readCache, writeCache } from "./utils/cache";

const ROUTES_KEY = "wm_routes";

const DEFAULT_ROUTES = {
  page_home: "/",
  page_signin: "/signin",
  page_signup: "/signup",
  page_first_sign_in: "/auth/first-sign-in",
  page_set_password: "/auth/set-password",
  api_create_org: "/organization/create",
  api_get_org: "/organization",
  api_verify_org: "/organization/verify",
  api_request_code: "/auth/request-code",
  api_verify_code: "/auth/verify-code",
  api_set_password: "/auth/set-password",
  api_login: "/auth/login",
  api_logout: "/auth/logout",
  api_me: "/account/me",
  api_user_profile: "/account/profile",
  api_list_employees: "/list-employees",
  api_invite_employee: "/employee/invite",
  api_update_employee: "/employee/{emp_id}",
  api_avatar_upload_url: "/account/avatar/upload-url",
  api_avatar_confirm: "/account/avatar/confirm",
  api_update_profile: "/account/profile",
};

const RoutesContext = createContext(DEFAULT_ROUTES);

export function RoutesProvider({ children }) {
  const [routes, setRoutes] = useState(() => {
    const cached = readCache(ROUTES_KEY);
    return cached ? { ...DEFAULT_ROUTES, ...cached } : DEFAULT_ROUTES;
  });

  useEffect(() => {
    let active = true;
    apiRequest("/app-config")
      .then((data) => {
        if (!active || !data) return;
        const merged = { ...DEFAULT_ROUTES, ...data };
        writeCache(ROUTES_KEY, merged);
        setRoutes((prev) =>
          JSON.stringify(prev) === JSON.stringify(merged) ? prev : merged
        );
      })
      .catch(() => {
        // Keep cached/default routes silently on failure
      });
    return () => {
      active = false;
    };
  }, []);

  return <RoutesContext.Provider value={routes}>{children}</RoutesContext.Provider>;
}

export function useRoutes() {
  return useContext(RoutesContext);
}
