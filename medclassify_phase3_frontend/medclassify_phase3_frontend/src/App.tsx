import { Layout } from "./components/Layout";
import { Empty } from "./components/ui";
import { Link, match, useLocation } from "./lib/router";
import AssessmentDetail from "./pages/AssessmentDetail";
import Assessments from "./pages/Assessments";
import Dashboard from "./pages/Dashboard";
import NewAssessment from "./pages/NewAssessment";
import Reference from "./pages/Reference";
import Settings from "./pages/Settings";

function Route() {
  const { path } = useLocation();
  if (path === "/") return <Dashboard />;
  if (path === "/new") return <NewAssessment />;
  if (path === "/assessments") return <Assessments />;
  const m = match("/assessments/:id", path);
  if (m) return <AssessmentDetail key={m.id} id={m.id} />;
  if (path === "/reference") return <Reference />;
  if (path === "/settings") return <Settings />;
  return <Empty>This page doesn't exist. <Link to="/" className="font-medium text-registry underline">Go to the work queue</Link>.</Empty>;
}

export default function App() {
  return <Layout><Route /></Layout>;
}
