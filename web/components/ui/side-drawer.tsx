'use client';
import type {ReactNode} from 'react';
import {Sheet,SheetContent,SheetDescription,SheetHeader,SheetTitle} from '@/components/ui/sheet';

// Uses the Studio Admin sheet component so forms share its modal, focus and keyboard behavior.
export function SideDrawer({title,onClose,children,footer,wide=false}:{title:string;onClose:()=>void;children:ReactNode;footer?:ReactNode;wide?:boolean}){
 return <Sheet open onOpenChange={open=>{if(!open)onClose()}}><SheetContent side="right" className={`!w-full gap-0 !max-w-none p-0 sm:rounded-l-2xl ${wide?'sm:!w-[min(780px,100vw)]':'sm:!w-[min(560px,100vw)]'}`}><SheetHeader className="shrink-0 border-b px-5 py-4 pr-14"><SheetTitle>{title}</SheetTitle><SheetDescription className="sr-only">Manage {title.toLowerCase()} in this panel.</SheetDescription></SheetHeader><div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-5">{children}</div>{footer&&<div className="shrink-0 border-t bg-popover px-5 py-4 pb-[max(16px,env(safe-area-inset-bottom))]">{footer}</div>}</SheetContent></Sheet>;
}
