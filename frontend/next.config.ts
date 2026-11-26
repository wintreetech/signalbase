import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  agentRules: false,
  devIndicators: false,
  poweredByHeader: false,
  async rewrites() {
    const apiHostPort = process.env.SIGNALBASE_API_HOSTPORT;
    return apiHostPort ? [{ source: "/api/v1/:path*", destination: `http://${apiHostPort}/api/v1/:path*` }] : [];
  },
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "X-Frame-Options", value: "DENY" },
      { key: "Referrer-Policy", value: "no-referrer" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] }];
  },
};
export default config;
