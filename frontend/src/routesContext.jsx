import { createContext, useContext, useEffect, useState } from "react";
import { apiRequest } from "./api/client";

const DEFAULT_ROUTES = {
  page_home: "/",
  page_signin: "/signin",
  page_signup: "/signup",
  page_first_sign_in: "/auth/account/first-sign-in",
  page_set_password: "/auth/account/set-password",
  api_create_org: "/organization",
  api_verify_org: "/organization/verify",
  api_request_code: "/auth/account/request-code",
  api_verify_code: "/auth/account/verify-code",
  api_set_password: "/auth/account/set-password",
  api_login: "/auth/account/login",
  api_logout: "/auth/account/logout",
  api_me: "/auth/account/me",
  api_list_employees: "/list-employees",
  api_invite_employee: "/employee/invite",
};

const RoutesContext = createContext(DEFAULT_ROUTES);

export function RoutesProvider({ children }) {
  const [routes, setRoutes] = useState(null);

  useEffect(() => {
    let active = true;
    apiRequest("/app-config")
      .then((data) => {
        if (active) setRoutes({ ...DEFAULT_ROUTES, ...data });
      })
      .catch(() => {
        if (active) setRoutes(DEFAULT_ROUTES);
      });
    return () => {
      active = false;
    };
  }, []);

  if (!routes) return null;

  return <RoutesContext.Provider value={routes}>{children}</RoutesContext.Provider>;
}

export function useRoutes() {
  return useContext(RoutesContext);
}
