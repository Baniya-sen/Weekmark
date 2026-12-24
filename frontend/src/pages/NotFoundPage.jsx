import { Link } from "react-router-dom";
import Layout from "../components/Layout";

export default function NotFoundPage() {
  return (
    <Layout
      title="Page not found"
      subtitle="The page you’re looking for doesn’t exist or has moved."
    >
      <Link className="go" to="/">
        Go home
      </Link>
      <Link className="alt" to="/signin">
        Sign in
      </Link>
    </Layout>
  );
}
