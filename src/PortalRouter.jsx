import PolicePortal from './features/PolicePortal';
import CameraOwnerPortal from './features/CameraOwnerPortal';
export default function PortalRouter(){
 const path=window.location.pathname;
 if(path==='/owner') return <CameraOwnerPortal/>;
 if(path==='/police') return <PolicePortal/>;
 return null;
}
