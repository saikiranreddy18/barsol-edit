"""Move a shaped line of text along a tracked curve, preserving reading order."""
import cv2 as cv
import numpy as np

def curve(points):
    p=np.vstack([2*points[0]-points[1],points,2*points[-1]-points[-2]])
    t=np.linspace(0,1,60,endpoint=False)[:,None]
    pieces=[]
    for a,b,c,d in zip(p,p[1:],p[2:],p[3:]):
        pieces.append(b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(-a+3*b-3*c+d))))
    xy=np.vstack(pieces+[points[-1:]])
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]
    if s[-1]<10:raise ValueError('Caption path is too short')
    return np.stack([np.interp(np.arange(int(s[-1])),s,v) for v in xy.T],axis=1)

def flow(frame,b,i,fps,fonts,glyph,ink,paint,rgb):
    H,W=frame.shape[:2];L=min(H,W)
    keys=b.get('path_keys') or [{'f':b['in_f'],'points':b['path']}]
    points=np.asarray([k['points'] for k in keys],float)
    if points.ndim!=3 or points.shape[1]<2 or points.shape[2]!=2:raise ValueError('Use matching normalized path points')
    times=[k['f'] for k in keys]
    if any(a>=c for a,c in zip(times,times[1:])):raise ValueError('Order the path keys by frame')
    poly=np.array([np.interp(i,times,v) for v in points.reshape(len(keys),-1).T]).reshape(-1,2)
    path=curve(poly*[W,H]);n=len(path)
    tangent=np.gradient(path,axis=0)
    h=L*.062*b.get('size',1)
    words=b['words'];focus=b.get('focus',0)
    widths=[];runs=[]
    for j,word in enumerate(words):
        face=fonts[word.get('font','heavy' if j==focus else 'body')]
        g=glyph(face,word['text'])
        height,drop=ink(face,word['text'],h*(1.15 if j==focus else 1))
        width=height*g.shape[1]/g.shape[0]
        scale=min(1,n*.43/width)
        widths.append(width*scale);runs.append((g,height*scale,drop*scale))
    widths=np.asarray(widths)
    centers=np.cumsum(widths)-widths/2+np.arange(len(words))*L*b.get('gap',.032)
    times=np.array([w['f'] for w in words],float)
    if np.any(np.diff(times)<=0):raise ValueError('Combine simultaneous words into a single shaped run for stream')
    # Smooth the transport around each new word. Long syllables slow the entire line.
    tail=b.get('hold',.34)*fps
    pos=np.interp(i,times,centers)
    if i>times[-1]+tail:
        pos+=n*.88*((i-times[-1]-tail)/max(1,b['out_f']-times[-1]-tail))**2
    read=n*b.get('read_at',.67)
    for j,((g,hh,drop),ww) in enumerate(zip(runs,widths)):
        center=read+centers[j]-pos
        fade=np.clip((i-times[j]+.12*fps)/(.13*fps),0,1)
        if fade<=0 or center+ww/2<0 or center-ww/2>n:continue
        lo=max(0,int(center-ww/2));hi=min(n,int(center+ww/2)+2)
        segment=path[lo:hi]
        if not len(segment):continue
        reach=hh*.7+abs(drop)
        x0,y0=np.maximum(0,np.floor(segment.min(0)-reach)).astype(int)
        x1,y1=np.minimum([W,H],np.ceil(segment.max(0)+reach)).astype(int)
        if x1<=x0 or y1<=y0:continue
        yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32)
        # Invert the curved baseline to texture coordinates for every output pixel.
        s=np.full_like(xx,center)
        for _ in range(5):
            k=np.clip(np.rint(s).astype(int),0,n-1)
            dx=xx-path[k,0];dy=yy-path[k,1];tx=tangent[k,0];ty=tangent[k,1]
            s=k+dx*tx+dy*ty
        v=(dy*tx-dx*ty-drop)/hh+.5
        u=(s-center)/ww+.5
        mask=cv.remap(g,(u*g.shape[1]).astype('float32'),(v*g.shape[0]).astype('float32'),cv.INTER_LINEAR)
        edge=np.clip(np.minimum(s,n-s)/max(1,.075*n),0,1)
        mask=(mask*edge).astype('uint8')
        col=rgb(words[j].get('color',b['accent'] if j==focus else b['ink']))
        paint(frame,mask,(x0+x1)/2,(y0+y1)/2,col,float(fade),shadow=False)
