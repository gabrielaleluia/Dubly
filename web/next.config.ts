import type { NextConfig } from "next";

// O navegador fala direto com a API (NEXT_PUBLIC_API_URL). Nada de rewrites:
// o proxy do Next limita o corpo da requisicao a 10 MB e quebraria os uploads.
const nextConfig: NextConfig = {
  output: "standalone",
  reactStrictMode: true,
  poweredByHeader: false,
};

export default nextConfig;
