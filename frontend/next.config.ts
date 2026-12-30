import type { NextConfig } from "next";

const api = process.env.SENTRIQ_API_URL ?? "http://127.0.0.1:8900";

const config: NextConfig = {
  devIndicators: false,
  poweredByHeader: false,
  turbopack: { root: __dirname },
  rewrites: async () => [{ source: "/api/:path*", destination: `${api}/api/:path*` }],
  headers: async () => [{
    source: "/:path*",
    headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      { key: "Strict-Transport-Security", value: "max-age=31536000" },
    ],
  }],
};
export default config;
