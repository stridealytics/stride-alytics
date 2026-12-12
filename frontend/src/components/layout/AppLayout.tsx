import { Outlet, useLocation } from "react-router-dom";
import { Suspense, useState } from "react";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";
import { DisclaimerModal } from "./DisclaimerModal";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { Toaster } from "../ui/Toaster";

export function AppLayout() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen flex bg-gray-50">
      <Sidebar open={open} onClose={() => setOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0">
        <Header onMenu={() => setOpen((o) => !o)} />
        <main className="flex-1 py-4 px-3 lg:px-4">
          <ErrorBoundary resetKey={pathname}>
            <Suspense fallback={<p role="status" className="text-sm text-gray-500">Loading…</p>}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
      <Toaster />
      <DisclaimerModal />
    </div>
  );
}
