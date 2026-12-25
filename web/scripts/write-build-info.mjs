import {writeFileSync} from 'node:fs';
const action=process.env.SMARTBUS_WEB_ACTION==='rollback'?'rollback':'update';
const info={id:new Date().toISOString()+'-'+Math.random().toString(36).slice(2,8),action};
writeFileSync(new URL('../public/build-info.json',import.meta.url),JSON.stringify(info));
writeFileSync(new URL('../lib/build-info.ts',import.meta.url),`export const currentBuild=${JSON.stringify(info)} as const;\n`);
