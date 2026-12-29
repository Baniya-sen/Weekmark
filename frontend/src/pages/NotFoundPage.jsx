import Layout from "../components/Layout";
import { useRoutes } from "../routesContext";

export default function NotFoundPage() {
  const routes = useRoutes();

  return (
    <Layout
      title="Page not found"
      subtitle="The page you’re looking for doesn’t exist or has moved."
    >
      <a className="go" href={routes.page_home}>
        Go home
      </a>
      <a className="alt" href={routes.page_signin}>
        Sign in
      </a>
    </Layout>
  );
}
