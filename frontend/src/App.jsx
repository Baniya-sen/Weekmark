import { BrowserRouter, Route, Routes } from "react-router-dom";
import HomePage from "./pages/HomePage";
import SignInPage from "./pages/SignInPage";
import EmployerSetupPage from "./pages/EmployerSetupPage";
import FirstSignInPage from "./pages/FirstSignInPage";
import SetPasswordPage from "./pages/SetPasswordPage";
import NotFoundPage from "./pages/NotFoundPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/signup" element={<EmployerSetupPage />} />
        <Route path="/auth/account/first-sign-in" element={<FirstSignInPage />} />
        <Route path="/auth/account/first-sign-in/" element={<FirstSignInPage />} />
        <Route path="/auth/account/set-password" element={<SetPasswordPage />} />
        <Route path="/auth/account/set-password/" element={<SetPasswordPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </BrowserRouter>
  );
}
