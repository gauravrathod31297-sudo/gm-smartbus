export type RoadNavigation={available:boolean;reason?:string;geometry?:[number,number][];distance_m?:number;duration_s?:number;snap_distance_m?:number;snapped_origin?:[number,number];steps?:{road:string;type:string;modifier:string;distance_m:number;location?:[number,number]}[]};

export function navigationQuery(origin:{latitude:number;longitude:number},stop:{latitude:number;longitude:number}){
 const params=new URLSearchParams({origin_lat:String(origin.latitude),origin_lon:String(origin.longitude),stop_lat:String(stop.latitude),stop_lon:String(stop.longitude)});
 return params.toString();
}

export function nextInstruction(route:RoadNavigation|null){
 const step=route?.steps?.find(s=>s.distance_m>15&&s.type!=='depart'&&s.type!=='arrive');
 if(!step)return 'Continue on the road to the selected stop';
 const direction=step.modifier==='left'||step.modifier==='right'?`Turn ${step.modifier}`:step.type==='roundabout'?'Enter roundabout':'Continue';
 return `${direction} onto ${step.road}`;
}
