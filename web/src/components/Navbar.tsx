"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Dashboard" },
  { href: "/new", label: "Dublar" },
  { href: "/transcribe", label: "Transcrever" },
  { href: "/cut", label: "Cortar" },
  { href: "/download", label: "Baixar" },
  { href: "/jobs", label: "Jobs" },
];

export default function Navbar() {
  const path = usePathname();
  const [version, setVersion] = useState<string | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let alive = true;
    const check = () =>
      api.health()
        .then((h) => { if (alive) { setVersion(h.version); setOnline(true); } })
        .catch(() => alive && setOnline(false));
    check();
    const t = setInterval(check, 15000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  return (
    <header className="sticky top-0 z-20 border-b border-zinc-800 bg-zinc-950/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2">
          <span className="text-lg font-bold text-zinc-100">🎙️ Dubly</span>
          {!!version && <span className="rounded bg-violet-900/60 px-1.5 py-0.5 text-xs text-violet-200">v{version}</span>}
          {online === false && <span className="rounded bg-red-900/60 px-1.5 py-0.5 text-xs text-red-200">API offline</span>}
        </Link>
        <nav className="flex flex-wrap gap-1">
          {LINKS.map((l) => {
            const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
            return (
              <Link key={l.href} href={l.href}
                className={`rounded-md px-3 py-1.5 text-sm ${active ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-100"}`}>
                {l.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
