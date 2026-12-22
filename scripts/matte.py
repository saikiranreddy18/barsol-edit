"""Cut the speaker out of a plate, or trace a caption path around their silhouette."""
import argparse,json,subprocess,sys
from pathlib import Path
import cv2 as cv
import numpy as np

MODEL=Path(__file__).resolve().parents[1]/'assets'/'models'/'selfie_segmenter.tflite'

HQ_URL='https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite'

def hq_model():
    """Google's larger multiclass selfie model, cached outside the skill."""
    f=Path.home()/'.cache'/'barsol-edit'/'selfie_multiclass_256x256.tflite'
    if not f.is_file():
        import urllib.request
        f.parent.mkdir(parents=True,exist_ok=True);tmp=f.with_suffix('.part')
        try:urllib.request.urlretrieve(HQ_URL,tmp)
        except OSError as exc:raise ValueError(f'Could not download the hq model ({exc}). Leave out --model to use the bundled one') from exc
        tmp.replace(f)
    return f

def make(a):
    """White person, black background, soft edges, frame-for-frame with the plate."""
    import mediapipe as mp
    from mediapipe.tasks.python import vision,BaseOptions
    cap=cv.VideoCapture(a.plate)
    if not cap.isOpened():raise ValueError('Cannot open plate')
    W,H,fps,n=int(cap.get(3)),int(cap.get(4)),cap.get(5),int(cap.get(7))
    rate=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=r_frame_rate','-of','csv=p=0',a.plate],text=True).strip().strip(',')
    if Path(a.out).exists():raise FileExistsError('Use a fresh output file')
    opts=vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=str(hq_model() if a.model=='hq' else a.model)),
        running_mode=vision.RunningMode.VIDEO,output_confidence_masks=True,output_category_mask=False)
    enc=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','gray','-s',f'{W}x{H}','-r',rate,'-i','pipe:0',
        '-c:v','libx264','-preset','fast','-crf','14','-pix_fmt','yuv420p',a.out],stdin=subprocess.PIPE)
    small=(max(2,W//2),max(2,H//2));prev=None;count=0;areas=[]
    try:
        with vision.ImageSegmenter.create_from_options(opts) as seg:
            while True:
                ok,frame=cap.read()
                if not ok:break
                img=cv.cvtColor(frame,cv.COLOR_BGR2RGB)
                res=seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=img),round(count*1000/fps)).confidence_masks
                # One mask is the person. Several masks put the background first.
                raw=np.squeeze(res[0].numpy_view());person=raw if len(res)==1 else 1-raw
                guide=cv.resize(frame,small,interpolation=cv.INTER_AREA)
                mask=cv.resize(person.astype(np.float32),small,interpolation=cv.INTER_LINEAR)
                if hasattr(cv,'ximgproc'):mask=cv.ximgproc.guidedFilter(guide,mask,max(4,small[0]//60),40.)
                mask=np.clip((mask-.3)/.45,0,1)
                # Steady edges that flicker while a real move still replaces the old frame at once.
                if prev is not None:
                    keep=np.clip(1-np.abs(mask-prev)*2.5,0,1)*.45
                    mask=mask*(1-keep)+prev*keep
                prev=mask;areas.append(float((mask>.5).mean()))
                enc.stdin.write((cv.resize(mask,(W,H))*255).astype(np.uint8).tobytes());count+=1
    finally:
        cap.release();enc.stdin.close();status=enc.wait()
    if status or count!=n:raise RuntimeError(f'Partial matte, {count}/{n} frames, encoder status {status}')
    print(f'Matte of {count} frames. Person covers {min(areas):.0%} to {max(areas):.0%} of the frame.')
    if min(areas)<.02:print('WARNING: the person is missing in some frames. Check those shots before using "behind".')

def check(a):
    """Person over solid green on a contact sheet, so bad edges are obvious."""
    p,m=cv.VideoCapture(a.plate),cv.VideoCapture(a.matte);n=int(p.get(7));tiles=[]
    for k in range(6):
        i=int((k+.5)*n/6)
        for c in (p,m):c.set(cv.CAP_PROP_POS_FRAMES,i)
        (ok,f),(ok2,g)=p.read(),m.read()
        if not(ok and ok2):continue
        g=cv.resize(g,(f.shape[1],f.shape[0]))[:,:,:1].astype(np.float32)/255
        f=(f*g+np.float32([40,220,0])*(1-g)).astype(np.uint8)
        cv.putText(f,f'f{i}',(12,40),cv.FONT_HERSHEY_SIMPLEX,1.2,(255,0,255),3);tiles.append(cv.resize(f,(420,round(420*f.shape[0]/f.shape[1]))))
    if not tiles:raise ValueError('Could not read matching frames')
    rows=[np.hstack(tiles[k:k+3]) for k in range(0,len(tiles)-len(tiles)%3,3)] or [np.hstack(tiles)]
    cv.imwrite(a.out,np.vstack(rows));print('Wrote',a.out)

def arch_fit(top,w,h,L):
    """Lowest arch centre whose letters stay off the highest silhouette of the beat."""
    peak=np.flatnonzero(top<=top.min()+.02*L).mean()
    # Inner edge of the lettering, with breathing room, across the usual reach of a short phrase.
    r=(.39-.047-.06)*L;t=np.radians(np.linspace(-52,52,53))
    cols=np.clip(np.rint(peak+.39*L*np.sin(t)),0,w-1).astype(int)
    return peak/w,np.floor((top[cols]+r*np.cos(t)).min()/h*100)/100

def path(a):
    """Emit path_keys that ride above hair and shoulders for one stream beat."""
    cap=cv.VideoCapture(a.matte)
    if not cap.isOpened():raise ValueError('Cannot open matte')
    W,H,fps,n=int(cap.get(3)),int(cap.get(4)),cap.get(5),int(cap.get(7))
    if not 0<=a.in_f<a.out_f<=n:raise ValueError(f'Use frames inside 0-{n}')
    L=min(W,H);S=4;w,h=W//S,H//S
    step=max(1,round(fps/3));wanted=sorted({*range(a.in_f,a.out_f,step),a.out_f-1})
    lines=[];tops=[]
    for i in range(a.out_f):
        if i not in wanted:cap.grab();continue
        ok,g=cap.read()
        if not ok:raise ValueError(f'Matte ends at frame {i}')
        m=(cv.resize(g[:,:,0],(w,h),interpolation=cv.INTER_AREA)>110).astype(np.uint8)
        k,lab,stat,_=cv.connectedComponentsWithStats(m)
        if k<2:raise ValueError(f'No person in the matte at frame {i}')
        m=lab==1+np.argmax(stat[1:,4])
        top=np.where(m.any(0),m.argmax(0),h).astype(float);tops.append(top)
        # Offset by the clearance, then allow only gentle slopes so letters never pinch.
        d=np.abs(np.arange(w)[:,None]-np.arange(w)[None])
        y=(top[None]+a.slope*d).min(1)-a.clearance*L/S
        lines.append(np.clip(y,0,.62*h))
    y=np.array(lines)
    pad=np.pad(y,((1,1),(0,0)),mode='edge')
    y=np.minimum(np.minimum(pad[:-2],pad[1:-1]),pad[2:])
    pad=np.pad(y,((1,1),(0,0)),mode='edge');y=(pad[:-2]+2*pad[1:-1]+pad[2:])/4
    xs=np.linspace(.03,.97,9)
    keys=[{'f':int(f),'points':[[round(float(x),3),round(float(r[min(w-1,int(x*w))]/h),3)] for x in xs]} for f,r in zip(wanted,y)]
    Path(a.out).write_text(json.dumps(keys)+'\n',encoding='utf-8')
    head=min(p[1] for k in keys for p in k['points'])
    print(f'{len(keys)} path keys. Highest point is {head:.0%} down the frame.')
    ax,ay=arch_fit(np.min(tops,axis=0),w,h,L/S)
    if ay*h-.45*L/S>0:print(f'For an arch at default radius and size, x {ax:.2f} and y {ay:.2f} or less clears the head.')
    else:print('An arch at default radius does not fit above this head.')
    if head<.07:print('WARNING: not enough headroom. Reframe lower, or use quiet or arch beside the speaker.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('make',help=make.__doc__);s.add_argument('plate');s.add_argument('out');s.add_argument('--model',default=MODEL,help='"hq" for the larger downloaded model, or a .tflite path')
    s=sub.add_parser('check',help=check.__doc__);s.add_argument('plate');s.add_argument('matte');s.add_argument('out')
    s=sub.add_parser('path',help=path.__doc__);s.add_argument('matte');s.add_argument('out')
    s.add_argument('--in-f',type=int,required=True);s.add_argument('--out-f',type=int,required=True)
    s.add_argument('--clearance',type=float,default=.075,help='Gap above the hair, as a share of the short edge')
    s.add_argument('--slope',type=float,default=.75,help='Steepest rise of the path')
    a=p.parse_args()
    try:{'make':make,'check':check,'path':path}[a.cmd](a)
    except (OSError,ValueError,RuntimeError,ImportError) as exc:sys.exit(f'{type(exc).__name__}: {exc}')
