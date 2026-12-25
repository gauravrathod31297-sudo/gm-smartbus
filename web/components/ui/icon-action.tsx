import type {ComponentProps,ReactNode} from 'react';
import {Button} from '@/components/ui/button';

export function IconAction({label,icon,danger=false,className='',...props}:{label:string;icon:ReactNode;danger?:boolean}&Omit<ComponentProps<typeof Button>,'children'|'aria-label'|'title'|'variant'|'size'>){
 return <Button type="button" variant="outline" size="sm" aria-label={label} title={label} className={`h-9 w-9 p-0 ${danger?'text-bad hover:bg-bad-soft hover:border-bad':''} ${className}`} {...props}>{icon}</Button>;
}
