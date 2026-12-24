import { Link } from "react-router-dom";
import Layout from "../components/Layout";
import { useRoutes } from "../routesContext";

export default function NotFoundPage() {
  const routes = useRoutes();

  return (
    <Layout
      title="Page not found"
      subtitle="The page you’re looking for doesn’t exist or has moved."
    >
      <Link className="go" to={routes.page_home}>
        Go home
      </Link>
      <Link className="alt" to={routes.page_signin}>
        Sign in
      </Link>
    </Layout>
  );
}
