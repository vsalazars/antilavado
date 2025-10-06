// next.config.ts
import type { NextConfig } from "next";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // En dev y prod: reescribe /api/* -> FastAPI
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${API_BASE}/:path*`, // ¡IMPORTANTE! conserva :path*
      },
    ];
  },
};

export default nextConfig;
