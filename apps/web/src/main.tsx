import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./styles.css";
import { Layout } from "./components/common";
import { SessionProvider, useSession } from "./lib/session";
import Login from "./app/Login";
import Onboarding from "./app/Onboarding";
import Inbox from "./app/inbox/Inbox";
import JobDetail from "./app/jobs/[id]/JobDetail";
import Studio from "./app/studio/[id]/Studio";
import Pipeline from "./app/pipeline/Pipeline";
import Messages from "./app/messages/Messages";
import Runs from "./app/runs/Runs";
import RunDetail from "./app/runs/[id]/RunDetail";
import Analytics from "./app/analytics/Analytics";
import Settings from "./app/settings/Settings";

function Guard({ children }: { children: React.ReactNode }) {
  const { token, onboarded } = useSession();
  if (!token) return <Navigate to="/login" replace />;
  if (!onboarded) return <Navigate to="/onboarding" replace />;
  return <Layout>{children}</Layout>;
}

function App() {
  const { token } = useSession();
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/onboarding" element={token ? <Onboarding /> : <Navigate to="/login" replace />} />
      <Route path="/inbox" element={<Guard><Inbox /></Guard>} />
      <Route path="/jobs/:id" element={<Guard><JobDetail /></Guard>} />
      <Route path="/studio/:id" element={<Guard><Studio /></Guard>} />
      <Route path="/pipeline" element={<Guard><Pipeline /></Guard>} />
      <Route path="/messages" element={<Guard><Messages /></Guard>} />
      <Route path="/runs" element={<Guard><Runs /></Guard>} />
      <Route path="/runs/:id" element={<Guard><RunDetail /></Guard>} />
      <Route path="/analytics" element={<Guard><Analytics /></Guard>} />
      <Route path="/settings" element={<Guard><Settings /></Guard>} />
      <Route path="*" element={<Navigate to="/inbox" replace />} />
    </Routes>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <SessionProvider>
      <BrowserRouter><App /></BrowserRouter>
    </SessionProvider>
  </React.StrictMode>,
);
