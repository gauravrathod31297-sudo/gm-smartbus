// What needs a person first, in a company or on the platform. Made only from numbers the server counted; nothing is guessed.
export type Counts = Record<string, number>;
export type Attention = {level: 'bad' | 'warn'; text: string; detail: string; page: string};
type Facts = {buses?: Counts; drivers?: Counts; devices?: Counts; licence?: {days_remaining?: number | null}; trips_running?: number; applications?: number; portfolio?: Counts; failed_mail?: number};

const many = (n: number, one: string, more = one + 's') => `${n} ${n === 1 ? one : more}`;

export function attention({buses, drivers, devices, licence, trips_running: trips = 0, applications, portfolio, failed_mail: failed}: Facts): Attention[] {
 const days = licence?.days_remaining;
 const list: (Attention | false | undefined)[] = [
  !!drivers?.expired && {level: 'bad', text: `${many(drivers.expired, 'driver licence has', 'driver licences have')} expired`, detail: 'These drivers cannot be given a bus', page: 'Drivers'},
  !!trips && !!devices?.assigned && !devices.online && {level: 'bad', text: `No bus computer is online while ${many(trips, 'trip is', 'trips are')} running`, detail: 'Check power and mobile data in the buses', page: 'Devices'},
  !!portfolio?.expired && {level: 'bad', text: `${many(portfolio.expired, 'company licence has', 'company licences have')} expired`, detail: 'Renew it or talk to the company', page: 'Clients'},
  !!failed && {level: 'bad', text: `${many(failed, 'e-mail')} could not be sent`, detail: 'The reason is in the delivery list', page: 'Email delivery'},
  !!applications && {level: 'warn', text: `${many(applications, 'company waits', 'companies wait')} for your answer`, detail: 'Approve to create their workspace', page: 'Applications'},
  !!portfolio?.expiring && {level: 'warn', text: `${many(portfolio.expiring, 'company licence ends', 'company licences end')} within 30 days`, detail: 'Renew in time so that nobody is locked out', page: 'Clients'},
  !!buses?.needs_setup && {level: 'warn', text: `${many(buses.needs_setup, 'active bus needs', 'active buses need')} setup`, detail: 'A route, driver or computer is missing', page: 'Buses'},
  !!drivers?.expiring_soon && {level: 'warn', text: `${many(drivers.expiring_soon, 'driver licence ends', 'driver licences end')} within 30 days`, detail: 'Ask for the renewed licence in time', page: 'Drivers'},
  !!devices?.awaiting_activation && {level: 'warn', text: `${many(devices.awaiting_activation, 'bus computer is', 'bus computers are')} waiting to be paired`, detail: 'The code works only for a short time', page: 'Devices'},
  typeof days === 'number' && days <= 30 && {level: days <= 3 ? 'bad' : 'warn', text: days ? `Company licence ends in ${many(days, 'day')}` : 'Company licence ends today', detail: 'Ask the platform administrator to renew it', page: 'Licence'},
 ];
 const real = list.filter((item): item is Attention => !!item);
 return [...real.filter((x) => x.level === 'bad'), ...real.filter((x) => x.level === 'warn')];
}
