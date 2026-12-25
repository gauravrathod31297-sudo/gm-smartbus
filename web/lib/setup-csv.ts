export type SetupDetails={bus_name:string;registration:string;capacity:string;driver_name:string;phone:string;licence_number:string;licence_expires_on:string;platform:string};
export type SetupStop={name:string;name_hi:string;name_mr:string;name_gu:string;latitude:string;longitude:string};
export const setupHeaders=['bus_name','registration','capacity','driver_name','phone','licence_number','licence_expires_on','platform','sequence','stop_name','latitude','longitude','stop_name_hi','stop_name_mr','stop_name_gu'] as const;
const stopHeaders=['name','latitude','longitude','name_hi','name_mr','name_gu'] as const;

function rowsOf(text:string):string[][]{
 const rows:string[][]=[];let row:string[]=[],cell='',quoted=false;
 const source=text.replace(/^\uFEFF/,'');
 for(let i=0;i<source.length;i++){const char=source[i];
  if(quoted){if(char==='"'&&source[i+1]==='"'){cell+='"';i++;}else if(char==='"')quoted=false;else cell+=char;}
  else if(char==='"'){if(cell)throw new Error('Invalid CSV quotation.');quoted=true;}
  else if(char===','){row.push(cell);cell='';}
  else if(char==='\n'||char==='\r'){if(char==='\r'&&source[i+1]==='\n')i++;row.push(cell);if(row.some(value=>value.trim()))rows.push(row);row=[];cell='';}
  else cell+=char;
 }
 if(quoted)throw new Error('CSV has an unclosed quoted value.');
 row.push(cell);if(row.some(value=>value.trim()))rows.push(row);
 return rows;
}
function coordinate(value:string,kind:'latitude'|'longitude',line:number){const number=Number(value);if(!value.trim()||!Number.isFinite(number)||Math.abs(number)>(kind==='latitude'?90:180))throw new Error(`Row ${line}: invalid ${kind}.`);return value.trim();}
export function parseSetupCsv(text:string):{details:Partial<SetupDetails>;stops:SetupStop[]}{
 const rows=rowsOf(text);if(rows.length<3)throw new Error('CSV needs a header and at least two stops.');
 const headers=rows[0].map(value=>value.trim().toLowerCase());
 if(new Set(headers).size!==headers.length)throw new Error('CSV has duplicate column names.');
 const full=headers.includes('stop_name');
 const allowed=full?setupHeaders:stopHeaders;
 if(headers.some(value=>!allowed.includes(value as never)))throw new Error('CSV has an unknown column. Use the sample CSV headers.');
 if(!(full?['stop_name','latitude','longitude']:['name','latitude','longitude']).every(name=>headers.includes(name)))throw new Error('CSV needs stop name, latitude and longitude columns.');
 if(rows.length>101)throw new Error('Complete setup supports at most 100 stops.');
 const records=rows.slice(1).map((cells,index)=>{if(cells.length!==headers.length)throw new Error(`Row ${index+2}: column count does not match the header.`);return Object.fromEntries(headers.map((name,i)=>{const value=cells[i].trim();return [name,/^'[=+\-@]/.test(value)?value.slice(1):value]})) as Record<string,string>});
 if(full&&headers.includes('sequence')){const ordered=records.map((row,i)=>({row,sequence:Number(row.sequence),line:i+2}));if(ordered.some(item=>!Number.isInteger(item.sequence)||item.sequence<1||item.sequence>records.length)||new Set(ordered.map(item=>item.sequence)).size!==records.length)throw new Error('Sequence must contain every number from 1 to the last stop exactly once.');ordered.sort((a,b)=>a.sequence-b.sequence);records.splice(0,records.length,...ordered.map(item=>item.row));}
 const stops=records.map((row,index)=>({name:(row[full?'stop_name':'name']||'').trim(),latitude:coordinate(row.latitude,'latitude',index+2),longitude:coordinate(row.longitude,'longitude',index+2),name_hi:row[full?'stop_name_hi':'name_hi']||'',name_mr:row[full?'stop_name_mr':'name_mr']||'',name_gu:row[full?'stop_name_gu':'name_gu']||''}));
 if(stops.some(row=>row.name.length<2))throw new Error('Every stop needs a name of at least two characters.');
 const details:Partial<SetupDetails>={};
 if(full){for(const key of ['bus_name','registration','capacity','driver_name','phone','licence_number','licence_expires_on','platform'] as const){const values=records.map(row=>row[key]).filter(Boolean);if(new Set(values).size>1)throw new Error(`CSV has conflicting ${key} values.`);if(values[0])details[key]=values[0];}
  if(details.capacity&&(!Number.isInteger(Number(details.capacity))||Number(details.capacity)<1||Number(details.capacity)>200))throw new Error('Capacity must be a whole number from 1 to 200.');
  if(details.platform&&!['android','linux','iphone_web'].includes(details.platform))throw new Error('Device platform must be android, linux or iphone_web.');
  if(details.licence_expires_on&&!/^\d{4}-\d{2}-\d{2}$/.test(details.licence_expires_on))throw new Error('Licence expiry must use YYYY-MM-DD.');
 }
 return {details,stops};
}
const safeCell=(value:string,numeric:boolean)=>{const clean=value.replace(/^[\t\r\n]+/,'');return !numeric&&/^[=+\-@]/.test(clean)?"'"+clean:clean};
const encode=(value:string,numeric:boolean)=>'"'+safeCell(value,numeric).replaceAll('"','""')+'"';
export function setupCsv(details:SetupDetails,stops:SetupStop[]):string{
 const lines=[setupHeaders.join(',')];
 stops.forEach((stop,index)=>{const fields=[details.bus_name,details.registration,details.capacity,details.driver_name,details.phone,details.licence_number,details.licence_expires_on,details.platform,String(index+1),stop.name,stop.latitude,stop.longitude,stop.name_hi,stop.name_mr,stop.name_gu];lines.push(fields.map((value,i)=>encode(value,[2,8,10,11].includes(i))).join(','));});
 return '\uFEFF'+lines.join('\r\n')+'\r\n';
}
