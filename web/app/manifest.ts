import type { MetadataRoute } from 'next';

export default function manifest(): MetadataRoute.Manifest {
 return {
  id: '/',
  name: 'GM SmartBus Enterprise',
  short_name: 'SmartBus',
  description: 'Manage buses, trips and live tracking from your phone.',
  start_url: '/',
  scope: '/',
  display: 'standalone',
  background_color: '#fafafa',
  theme_color: '#075b46',
  icons: [
   { src: '/icons/smartbus-192.png', sizes: '192x192', type: 'image/png' },
   { src: '/icons/smartbus-512.png', sizes: '512x512', type: 'image/png' },
  ],
 };
}
