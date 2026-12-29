import { BrowserRouter, Route, Routes } from "react-router-dom";
import { RoutesProvider, useRoutes } from "./routesContext";
import { AuthProvider } from "./authContext";
import HomePage from "./pages/HomePage";
import SignInPage from "./pages/SignInPage";
import EmployerSetupPage from "./pages/EmployerSetupPage";
import FirstSignInPage from "./pages/FirstSignInPage";
import SetPasswordPage from "./pages/SetPasswordPage";
import ProfilePage from "./pages/ProfilePage";
import MetricsPage from "./pages/MetricsPage";
import NotFoundPage from "./pages/NotFoundPage";

function AppRoutes() {
  const r = useRoutes();

  return (
    <Routes>
      <Route path={r.page_home} element={<HomePage />} />
      <Route path={r.page_signin} element={<SignInPage />} />
      <Route path={r.page_signup} element={<EmployerSetupPage />} />
      <Route path={r.page_first_sign_in} element={<FirstSignInPage />} />
      <Route path={`${r.page_first_sign_in}/`} element={<FirstSignInPage />} />
      <Route path={r.page_set_password} element={<SetPasswordPage />} />
      <Route path={`${r.page_set_password}/`} element={<SetPasswordPage />} />
      <Route path="/profile" element={<ProfilePage />} />
      <Route path="/internal/metrics" element={<MetricsPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}

export default function App() {
  return (
    <RoutesProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </RoutesProvider>
  );
}
