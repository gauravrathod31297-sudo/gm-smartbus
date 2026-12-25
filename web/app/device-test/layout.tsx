import type {Metadata} from 'next';
export const metadata:Metadata={title:'iPhone Bus Test · GM SmartBus',manifest:'/device-test.webmanifest',appleWebApp:{capable:true,title:'SmartBus Bus Test',statusBarStyle:'default'}};
export default function DeviceTestLayout({children}:{children:React.ReactNode}){return <div data-look="light">{children}</div>;}
