'use client';
import type {Profile} from '@/lib/api';
import {attention, type Counts} from '@/lib/attention';
import {visiblePages} from '@/lib/pages';
import {useLoad} from '@/lib/use-load';

type Mail = {status: string; created_at: string};
type Loads = {
 dashboard: {counts: Counts; insights: Counts};
 buses: Counts;
 resources: {drivers: Counts; devices: Counts};
 licence: {plan: string; days_remaining?: number | null; active_users?: number; max_users?: number | null; portfolio?: Counts};
 mail: Mail[];
};

/** The numbers that the bell and the overview share, asked for only where the person may see them. */
export function useFacts(profile: Profile) {
 const platform = profile.code === 'platform', can = (permission: string) => profile.permissions.includes(permission);
 const {state, busy, reload} = useLoad<Loads>({
  dashboard: can('dashboard.read') && '/dashboard',
  buses: !platform && can('fleet.read') && '/fleet/buses/analytics',
  resources: !platform && can('fleet.read') && '/fleet/resources/analytics',
  licence: can('licences.read') && '/licence',
  mail: platform && can('settings.write') && '/mail?limit=100',
 });
 const buses = state.buses?.data, resources = state.resources?.data, licence = state.licence?.data;
 const yesterday = Date.now() - 86400000;
 const list = attention(platform
  ? {applications: state.dashboard?.data?.insights?.pending_applications, portfolio: licence?.portfolio, failed_mail: state.mail?.data?.filter((m) => m.status === 'failed' && Date.parse(m.created_at) > yesterday).length}
  : {buses, drivers: resources?.drivers, devices: resources?.devices, licence, trips_running: buses?.trips_running});
 const open = new Set(visiblePages(profile).map((p) => p.name));
 return {state, busy, reload, attention: list.filter((item) => open.has(item.page))};
}
export type Facts = ReturnType<typeof useFacts>;
