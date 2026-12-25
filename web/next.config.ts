import type { NextConfig } from 'next';
const config: NextConfig = { output: 'standalone', poweredByHeader: false,
 // satellite pictures change rarely
 headers: async () => [{ source: '/satellite/:path*', headers: [{ key: 'Cache-Control', value: 'public, max-age=604800' }] }] };
export default config;
