import type { NextConfig } from "next";

import { staticSecurityHeaders } from "./src/lib/security-headers";

// API_ORIGIN in deployed images (build arg, see docs/deployment.md); BACKEND_URL locally.
const backendUrl = process.env.API_ORIGIN ?? process.env.BACKEND_URL ?? "http://localhost:8000";
const hsts = backendUrl.startsWith("https://");

const nextConfig: NextConfig = {
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  poweredByHeader: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // Same-origin API: the browser only ever talks to Next.js, which forwards /api/* to the
  // backend. Session cookies stay first-party.
  async headers() {
    return [{ source: "/:path*", headers: staticSecurityHeaders(hsts) }];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
