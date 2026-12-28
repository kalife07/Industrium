import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        // Confirmation links carry a token in their address: never pass it on to other sites.
        { key: "Referrer-Policy", value: "same-origin" },
        // Browsers ignore it on http://localhost.
        { key: "Strict-Transport-Security", value: "max-age=31536000" },
        // Everything is behind a sign-in, so search engines have nothing to show.
        { key: "X-Robots-Tag", value: "noindex" },
      ],
    },
  ],
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
