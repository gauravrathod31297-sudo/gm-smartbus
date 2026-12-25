import {BadgeCheck,Bell,Building2,BusFront,ChartColumn,Download,Inbox,KeyRound,LayoutDashboard,MailCheck,MapPinned,Megaphone,Palette,Route,Router,ScrollText,Server,ShieldCheck,IdCard,Users,WandSparkles,type LucideIcon} from 'lucide-react';

export type Tone='violet'|'indigo'|'blue'|'cyan'|'teal'|'green'|'amber'|'rose'|'pink'|'slate';

/** A glossy coloured symbol. It always stands beside words, so it is hidden from screen readers. */
export function Tile({icon:Icon,tone='violet',size='',className=''}:{icon:LucideIcon;tone?:Tone;size?:''|'small'|'big'|'huge';className?:string}){
 return <span className={`tile t-${tone} ${size} ${className}`} aria-hidden="true"><Icon/></span>;
}

// One symbol and colour for each page, wherever it is named.
export const PAGE_LOOK:Record<string,[LucideIcon,Tone]>={
 Overview:[LayoutDashboard,'violet'],Buses:[BusFront,'blue'],Drivers:[IdCard,'cyan'],Devices:[Router,'indigo'],'Complete setup':[WandSparkles,'violet'],
 'Live tracking':[MapPinned,'green'],'Routes & stops':[Route,'teal'],Announcements:[Megaphone,'amber'],Users:[Users,'pink'],Roles:[ShieldCheck,'violet'],Sessions:[KeyRound,'slate'],
 Reports:[ChartColumn,'amber'],'Audit logs':[ScrollText,'slate'],Applications:[Inbox,'amber'],Clients:[Building2,'indigo'],'Email delivery':[MailCheck,'blue'],
 Branding:[Palette,'pink'],SMTP:[Server,'blue'],Notifications:[Bell,'rose'],Licence:[BadgeCheck,'green'],Downloads:[Download,'cyan'],
};
export function PageTile({page,size}:{page:string;size?:''|'small'|'big'|'huge'}){const [icon,tone]=PAGE_LOOK[page];return <Tile icon={icon} tone={tone} size={size}/>}
