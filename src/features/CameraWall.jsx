import {useState} from 'react';
import {Video,Expand,Radio} from 'lucide-react';
const clips=['3121459','854213','3129671','854213'];
export default function CameraWall({cameras,active,onSelect,paused=false}){
const[failed,F]=useState({});
return <div className="camera-wall">{cameras.slice(0,4).map((c,i)=><button key={c.id} className={active===c.id?'tile active-tile':'tile'} onClick={()=>onSelect(c.id)}><div className="tile-image">{!failed[c.id]&&!paused&&<video autoPlay loop muted playsInline onError={()=>F(x=>({...x,[c.id]:true}))}><source src={'https://videos.pexels.com/video-files/'+clips[i]+'/'+clips[i]+'-hd_1920_1080_25fps.mp4'}/></video>}{(failed[c.id]||paused)&&<div className="road-fallback"><span>{paused?'FEED PAUSED':'AWAITING VIDEO SOURCE'}</span></div>}<div className="vignette"/><div className="bbox"><i/><i/><i/><i/></div><label>{i%2?'CAR 0.96':'VEHICLE 0.98'} / ID {2041+i}</label><small>{paused?'HOLD':('14:32:0'+(8+i))}</small><span className="tile-expand"><Expand size={12}/></span></div><footer><span><i/> {c.id} / {c.name}</span><b>{c.status} · {c.n} OBJECTS</b></footer></button>)}</div>
}