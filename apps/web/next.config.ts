import type { NextConfig } from "next";

const apiOrigin = process.env.API_INTERNAL_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  devIndicators:false,
  async rewrites() {
    return [
      {
        source: "/api/v2/:path*",
        destination: `${apiOrigin}/api/v2/:path*`,
      },
    ];
  },
};

export default nextConfig;

