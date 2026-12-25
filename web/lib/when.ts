const DAY = 86400000;
const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** Today, Tomorrow, a weekday within six days, otherwise the date. */
export function dayWord(at: Date, now = new Date()) {
 const days = Math.round((midnight(at) - midnight(now)) / DAY);
 if (days === 0) return 'Today';
 if (days === 1) return 'Tomorrow';
 if (days === -1) return 'Yesterday';
 if (days > 1 && days < 7) return at.toLocaleDateString('en-GB', {weekday: 'long'});
 return at.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'});
}

export function ago(at: Date, now = new Date()) {
 const minutes = Math.floor((now.getTime() - at.getTime()) / 60000);
 const say = (n: number, unit: string) => `${n} ${unit}${n === 1 ? '' : 's'} ago`;
 if (minutes < 1) return 'just now';
 if (minutes < 60) return say(minutes, 'minute');
 if (minutes < 1440) return say(Math.floor(minutes / 60), 'hour');
 return say(Math.floor(minutes / 1440), 'day');
}

export const clock = (at: Date) => at.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'});
export const shortDate = (at: Date) => at.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'});
