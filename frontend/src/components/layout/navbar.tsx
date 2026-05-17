// Top navigation bar for the CORE16 fullstack boilerplate.
import { Activity } from "lucide-react";

export function Navbar() {
  return (
    <header className="border-b bg-white/80 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
        <div className="flex items-center gap-2 font-bold">
          <Activity className="h-5 w-5 text-primary" />
          CORE16 Supply Chain
        </div>
        <nav className="text-sm text-muted-foreground">Next.js + FastAPI Boilerplate</nav>
      </div>
    </header>
  );
}
