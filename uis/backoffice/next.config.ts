import type { NextConfig } from 'next';

const inventoryApiUrl = (process.env.NEXT_PUBLIC_INVENTORY_API_URL || 'http://127.0.0.1:8000')
  .replace(/\/+$/, '');

const nextConfig: NextConfig = {
  turbopack: {
    root: process.cwd(),
  },
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${inventoryApiUrl}/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: '/reset-password',
        headers: [{ key: 'Referrer-Policy', value: 'no-referrer' }],
      },
    ];
  },
};

export default nextConfig;
