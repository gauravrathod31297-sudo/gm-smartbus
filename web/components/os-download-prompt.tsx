'use client';

import { useEffect, useState } from 'react';
import { ArrowDownToLine, Laptop, Smartphone, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tile } from '@/components/ui/tile';

type Platform = 'android' | 'ubuntu' | 'windows';
type Artifact = { url: string; version: string; sha256: string };
type Catalog = Record<Platform, Artifact | null>;
type Props = { role: 'platform' | 'client' | null };

const titles: Record<Platform, string> = {
  android: 'Android',
  ubuntu: 'Ubuntu / Linux',
  windows: 'Windows',
};

function detectPlatform(): Platform | null {
  const nav = navigator as Navigator & { userAgentData?: { platform?: string } };
  const platform = `${nav.userAgentData?.platform || ''} ${navigator.platform || ''} ${navigator.userAgent || ''}`.toLowerCase();
  if (/android/.test(platform)) return 'android';
  if (/windows/.test(platform)) return 'windows';
  if (/linux|ubuntu/.test(platform)) return 'ubuntu';
  return null;
}

export function OsDownloadPrompt({ role }: Props) {
  const [platform, setPlatform] = useState<Platform | null>(null);
  const [artifact, setArtifact] = useState<Artifact | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // App-specific entry points are already deliberate; don't interrupt them.
    const query = new URLSearchParams(window.location.search);
    if (query.has('app') || window.location.pathname.startsWith('/device-test')) return;
    try {
      if (window.sessionStorage.getItem('gm-smartbus-os-download-dismissed') === '1') return;
    } catch { /* Private browsing may disable storage; keep the prompt usable. */ }

    const detected = detectPlatform();
    if (!detected) return;
    setPlatform(detected);
    let active = true;
    const endpoint = role === 'platform' ? '/api/deployment' : '/api/deployment/public-downloads';
    fetch(endpoint, { credentials: 'same-origin', cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error('Download list unavailable');
        return await response.json() as Catalog;
      })
      .then(data => {
        const key = role === 'platform'
          ? ({ android: 'admin_platform', ubuntu: 'admin_linux_platform', windows: 'admin_windows_platform' } as const)[detected]
          : detected;
        if (active) setArtifact((data as Record<string, Artifact | null>)?.[key] || null);
      })
      .catch(() => { if (active) setArtifact(null); })
      .finally(() => { if (active) setReady(true); });
    return () => { active = false; };
  }, [role]);

  function dismiss() {
    try { window.sessionStorage.setItem('gm-smartbus-os-download-dismissed', '1'); } catch { /* Ignore unavailable storage. */ }
    setReady(false);
  }

  if (!ready || !platform || !artifact) return null; // nothing to offer, nothing to show
  const Icon = platform === 'android' ? Smartphone : Laptop;
  return (
    <aside className="get-app" role="region" aria-label="Recommended SmartBus download">
      <Tile icon={Icon} tone="cyan" size="small"/>
      <p><b>{`GM SmartBus ${role === 'platform' ? 'Super Admin' : 'Client Admin'}${artifact.version ? ` ${artifact.version}` : ''} for ${titles[platform]}`}</b>
        <small>The same console as an app on this device.</small></p>
      <Button asChild size="sm"><a href={artifact.url}><ArrowDownToLine/>Download app</a></Button>
      <Button variant="ghost" size="icon-sm" onClick={dismiss} aria-label="Dismiss download recommendation"><X/></Button>
    </aside>
  );
}
