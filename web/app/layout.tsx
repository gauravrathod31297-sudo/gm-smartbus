import { GeistSans } from 'geist/font/sans';
import type { Metadata, Viewport } from 'next';
import './globals.css';
import 'leaflet/dist/leaflet.css';
import 'maplibre-gl/dist/maplibre-gl.css';
import {lookScript} from '@/lib/look-script';
import {WebReleasePrompt} from '@/components/web-release-prompt';
export const metadata: Metadata = {
 title: 'GM SmartBus · Enterprise',
 description: 'Your transport operations, connected.',
 applicationName: 'GM SmartBus',
 appleWebApp: { capable: true, title: 'GM SmartBus', statusBarStyle: 'default' },
 icons: { icon: '/icons/smartbus-192.png', apple: '/icons/smartbus-180.png' },
};
export const viewport: Viewport = { width: 'device-width', initialScale: 1, viewportFit: 'cover', themeColor: '#0c0e1f' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) { return <html lang="en" data-look="dark" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{ __html: lookScript }}/></head><body className={GeistSans.variable}>{children}<WebReleasePrompt/></body></html>; }
