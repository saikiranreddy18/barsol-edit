"""Frame-accurate type compositor for an edited plate. Input time is the final timeline."""
import math,json,subprocess,os,sys,argparse
from pathlib import Path
from functools import lru_cache
from fractions import Fraction
import numpy as np
import cv2 as cv
from PIL import Image, ImageFont, ImageDraw, features
from pace import read
from art import FONTS, hex_color, resolve, sample_hues

cv.setNumThreads(2)
def rgb(s):
    if len(s)!=7 or s[0]!='#': raise ValueError('Expected #RRGGBB')
    return tuple(bytes.fromhex(s[1:])[::-1])

def smooth(x):
    x=min(1,max(0,x));return 1-(1-x)**3

@lru_cache(256)
def glyph(font,text):
    f=ImageFont.truetype(covering(font,text),180)
    x,y,w,h=f.getbbox(text)
    im=Image.new('L',(max(1,w-x)+12,max(1,h-y)+12))
    ImageDraw.Draw(im).text((6-x,6-y),text,font=f,fill=255)
    return np.asarray(im.crop(im.getbbox() or (0,0,1,1)))

@lru_cache(512)
def ink(font,text,size):
    """Ink height and drop below center for a word set at one common letter size.

    glyph() crops to the ink, so fitting every crop to one height would inflate "now" and shrink "just".
    Size by the ascender instead and keep all words on a shared baseline. size is that ascender height."""
    f=ImageFont.truetype(covering(font,text),180)
    ref=-f.getbbox('d',anchor='ls')[1]
    # Measure drawn pixels. getbbox always includes the baseline, which is wrong for a dash or a quote mark.
    im=Image.new('L',(math.ceil(f.getlength(text))+240,900))
    ImageDraw.Draw(im).text((120,450),text,font=f,fill=255,anchor='ls')
    box=im.getbbox() or (0,450-ref,1,450)
    top,bottom=box[1]-450,box[3]-450
    k=size/ref
    return max(1,(bottom-top)*k),((top+bottom)/2+ref/2)*k

def resize(g,w,h):
    return cv.resize(g,(max(1,round(w)),max(1,round(h))),interpolation=cv.INTER_AREA if w<g.shape[1] else cv.INTER_CUBIC)

def paint(frame,g,x,y,col,alpha=1,angle=0,shadow=False):
    h,w=g.shape
    if angle:
        M=cv.getRotationMatrix2D((w*.5,h*.5),angle,1)
        ww,hh=math.ceil(abs(w*M[0,0])+abs(h*M[0,1])),math.ceil(abs(h*M[0,0])+abs(w*M[0,1]))
        M[:,2]+=[(ww-w)/2,(hh-h)/2]
        g=cv.warpAffine(g,M,(ww,hh));h,w=g.shape
    l,t=round(x-w/2),round(y-h/2)
    a,b=max(0,l),max(0,t);c,d=min(frame.shape[1],l+w),min(frame.shape[0],t+h)
    if a>=c or b>=d:return
    if shadow:
        pad=max(3,round(h*.16))
        blurred=cv.GaussianBlur(cv.copyMakeBorder(g,pad,pad,pad,pad,cv.BORDER_CONSTANT), (0,0),max(1,pad*.5))
        paint(frame,blurred,x,y+pad*.35,(0,0,0),.7*alpha)
    m=g[b-t:d-t,a-l:c-l,None].astype(np.float32)*(alpha/255)
    frame[b:d,a:c]=np.clip(frame[b:d,a:c]*(1-m)+np.float32(col)*m,0,255).astype(np.uint8)

def plane(frame,g,points,col):
    h,w=g.shape
    M=cv.getPerspectiveTransform(np.float32([[0,0],[w-1,0],[w-1,h-1],[0,h-1]]),np.float32(points))
    mask=cv.warpPerspective(g,M,(frame.shape[1],frame.shape[0]))
    paint(frame,mask,frame.shape[1]/2,frame.shape[0]/2,col)

BUNDLED=Path(__file__).resolve().parents[1]/'assets'/'fonts'
DEFAULT_FACES={'display':'Anton-Regular.ttf','body':'Poppins-Medium.ttf','heavy':'Poppins-Bold.ttf','italic':'DMSerifDisplay-Italic.ttf'}
TELUGU_FACES={'display':'Ramabhadra-Regular.ttf','body':'HindGuntur-Medium.ttf','heavy':'HindGuntur-Bold.ttf','italic':'Suranna-Regular.ttf'}
ROLE_OF={}

@lru_cache(1)
def system_fonts():
    home=Path.home()
    roots=[Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts',Path('/usr/share/fonts'),Path('/usr/local/share/fonts'),
           Path('/Library/Fonts'),Path('/System/Library/Fonts'),home/'Library/Fonts',home/'.fonts',home/'.local/share/fonts']
    return {f.name.lower():str(f) for r in roots if r.is_dir() for f in r.rglob('*') if f.suffix.lower() in ('.ttf','.otf','.ttc')}

def find_font(name):
    if (BUNDLED/name).is_file():return str(BUNDLED/name)
    return system_fonts().get(name.lower())

def auto_font(custom,key,preferred=None):
    """Accept a path or a bare file name. Bundled faces make a look identical on every machine."""
    if key in custom:
        path=custom[key] if Path(custom[key]).is_file() else find_font(Path(custom[key]).name)
        if not path:raise ValueError(f'Font missing: {custom[key]}')
    else:
        path=(find_font(preferred) if preferred else None) or find_font(DEFAULT_FACES[key])
        if not path:raise ValueError('Set a local font file for '+key)
    ROLE_OF[path]=key
    return path

@lru_cache(64)
def coverage(font):
    from fontTools.ttLib import TTFont
    f=TTFont(font,fontNumber=0,lazy=True);chars=set(f.getBestCmap());f.close()
    return chars

@lru_cache(512)
def covering(font,text):
    """Swap in a face that has every character, instead of drawing empty boxes."""
    need={ord(c) for c in text if not c.isspace() and ord(c) not in (0x200c,0x200d)}
    if need<=coverage(font):return font
    role=ROLE_OF.get(font,'body')
    for name in (TELUGU_FACES[role],TELUGU_FACES['heavy'],DEFAULT_FACES['heavy']):
        p=find_font(name)
        if p and need<=coverage(p):return p
    raise ValueError(f'No bundled font can draw {text!r}. Set "fonts" in the plan to a font file covering this script, and spell out emoji or symbols.')

def stream(frame,b,i,fps,fonts):
    from ribbon import flow
    flow(frame,b,i,fps,fonts,glyph,ink,paint,rgb)

def draw(frame,b,i,fps,fonts):
    H,W=frame.shape[:2]; L=min(W,H)
    kind=b['layout']; start=b['in_f']; dur=b['out_f']-start
    elapsed=i-start; u=elapsed/dur
    words=b.get('words',[]); k=b.get('focus',0)
    accent=rgb(b['accent']); ink=rgb(b['ink']); fit=globals()['ink']
    motion=b.get('entry','lift')
    def face(j):
        return fonts[words[j].get('font','heavy' if j==k else 'body')]
    def word_color(j,default):
        return rgb(words[j]['color']) if 'color' in words[j] else default
    def display_text(txt):
        return txt.upper() if b.get('case','upper')=='upper' else txt
    X=b.get('x',.5)*W
    def entrance(at,seconds=.16):
        seconds=0 if motion=='cut' else b.get('rise',seconds)
        return smooth((i-at+1)/max(1,min(seconds*fps,(b['out_f']-at)*.55)))
    def place(g,x,y,w,h,color,d,angle=0,shadow=False,travel=.035):
        if d<=0:return
        scale=1
        if motion=='slide': x-=(1-d)*.12*L
        elif motion=='slam':scale=1+.28*(1-d)
        elif motion=='bounce':scale=1-.36*(1-d)+.19*math.sin(d*math.pi)
        elif motion=='lift':y+=(1-d)*L*travel
        paint(frame,resize(g,w*scale,h*scale),x,y,color,d,angle,shadow)
    if kind=='clean':return
    if kind=='stream':
        stream(frame,b,i,fps,fonts)
    elif kind=='quiet':
        # Reveal into a stable, measured line. Split long groups at a balanced word boundary.
        runs=[glyph(face(j),w['text']) for j,w in enumerate(words)]
        sized=[fit(face(j),w['text'],L*(.064 if j==k else .058)*b.get('size',1)) for j,w in enumerate(words)]
        heights=[s[0] for s in sized];drops=[s[1] for s in sized]
        widths=[h*g.shape[1]/g.shape[0] for g,h in zip(runs,heights)]
        gap=L*b.get('gap',.034); cap=W*.80
        def length(lo,hi):return sum(widths[lo:hi])+max(0,hi-lo-1)*gap
        n=len(words); lines=[(0,n)]
        if n>1 and length(0,n)>cap:
            split=min(range(1,n),key=lambda q:max(length(0,q),length(q,n)))
            lines=[(0,split),(split,n)]
        fac=min(1,cap/max(length(a,z) for a,z in lines))
        # Tall scripts such as Telugu need more room between the two lines than Latin does.
        above=max(h/2-d for h,d in sized);below=max(h/2+d for h,d in sized)
        pitch=max(L*.09*b.get('size',1),(above+below)*1.08)
        for row,(a,z) in enumerate(lines):
            x=X-length(a,z)*fac/2;y=b.get('y',.646)*H+(row-(len(lines)-1)*.5)*pitch*fac
            for j in range(a,z):
                d=entrance(words[j]['f'],.10);w=widths[j]*fac;h=heights[j]*fac
                place(runs[j],x+w*.5,y+drops[j]*fac,w,h,word_color(j,accent if j==k and b.get('highlight') else ink),d,shadow=True)
                x+=w+gap*fac
    elif kind=='arch':
        # Rotate shaped words as units. Keep accents and combining marks attached.
        radius=b.get('radius',.39)*L;cy=b.get('y',.40)*H
        runs=[glyph(face(j),w['text']) for j,w in enumerate(words)]
        sized=[fit(face(j),w['text'],(.094 if j==k else .068)*L*b.get('size',1)) for j,w in enumerate(words)]
        hs=[s[0] for s in sized]
        ws=[h*g.shape[1]/g.shape[0] for g,h in zip(runs,hs)]
        gap=b.get('gap',.031)*L
        total=sum(ws)+(len(ws)-1)*gap
        fac=min(1,radius*math.radians(b.get('span',125))/total,.64*W/max(ws))
        offset=-total*fac/2
        for j,w in enumerate(words):
            d=entrance(w['f']);theta=(offset+ws[j]*fac/2)/radius+math.radians(b.get('tilt',0)+b.get('drift',-7)*(u-.5)+12*(1-d))
            if d:
                r=radius+(1-d)*.063*L-sized[j][1]*fac
                place(runs[j],X+r*math.sin(theta),cy-r*math.cos(theta),ws[j]*fac,hs[j]*fac,
                      word_color(j,accent if j==k else ink),d,-math.degrees(theta),True,0)
            offset+=(ws[j]+gap)*fac
    elif kind=='stack':
        sizes=[];gap=.027*L;cap=W*b.get('width',.80)
        for j,word in enumerate(words):
            font=word.get('font','display' if j==k else 'heavy')
            shown=display_text(word['text']) if j==k else word['text'];g=glyph(fonts[font],shown)
            h=fit(fonts[font],shown,L*(.25 if j==k else .105)*b.get('size',1))[0]
            w=min(cap,h*g.shape[1]/g.shape[0])
            h=w*g.shape[0]/g.shape[1]
            sizes.append((g,w,h))
        height=sum(t[2] for t in sizes)+gap*(len(words)-1)
        scale=min(1,H*b.get('height',.62)/height)
        top=H*b.get('y',.48)-height*scale/2
        for j,(g,w,h) in enumerate(sizes):
            d=entrance(words[j]['f'])
            place(g,X,top+h*scale/2,w*scale,h*scale,word_color(j,accent if j==k else ink),d)
            top+=(h+gap)*scale
    elif kind in ('wall','lockup','room'):
        title=b.get('title') or words[k]['text'].strip('.,?!')
        onset=b.get('hit_f',words[k]['f'] if words else start)
        d=entrance(onset,.19)
        col=ink if 0<=i-onset<b.get('ink_frames',b.get('white_frames',0)) else accent
        cy=b.get('y',.284 if kind=='wall' else .47)*H
        g=glyph(fonts[b.get('title_font','display')],display_text(title))
        if kind=='room':
            # Front projection, side faces and ceiling share vanishing edges.
            q=entrance(b.get('sides_f',start+round(.18*fps)),.28)
            ax=W*(.19+.036*q);ay=H*(.28+.036*q);bx=W-ax;by=H*.72
            plane(frame,g,[(ax,ay),(bx,ay),(bx,by),(ax,by)],ink)
            if q>0:
                m=ax*q
                for x,dx,key in ((ax,-m,'left_ink'),(bx,m,'right_ink')):
                    y1=ay-.35*H*q;y2=by+.35*H*q
                    pts=[(x+dx,y1),(x,ay),(x,by),(x+dx,y2)]
                    if dx>0:pts=[pts[1],pts[0],pts[3],pts[2]]
                    plane(frame,g,pts,rgb(b[key]) if key in b else ink)
                lid=glyph(fonts[b.get('title_font','display')],display_text(b.get('ceiling',title)))
                plane(frame,lid,[(ax-m,ay-.33*H*q),(bx+m,ay-.33*H*q),(bx,ay-2),(ax,ay-2)],col)
        elif d:
            w=W*b.get('width',.87)
            h=H*b.get('height',.37 if kind=='wall' else .25)
            if b.get('fit','stretch')=='natural':
                f=min(w/g.shape[1],h/g.shape[0]);w=g.shape[1]*f;h=g.shape[0]*f
            place(g,X,cy,w,h,col,d,travel=.06)
        if kind=='lockup' and b.get('script'):
            sg=glyph(fonts[b.get('script_font','italic')],b['script'])
            width=min(W*.78,L*.12*sg.shape[1]/sg.shape[0])
            q=entrance(b.get('script_f',start),.22)
            sh=width*sg.shape[0]/sg.shape[1]
            angle=b.get('script_angle',6)
            extent=(sh+width*abs(math.sin(math.radians(angle))))*.5
            th=H*b.get('height',.25)
            if b.get('fit')=='natural':th=min(th,W*b.get('width',.87)*g.shape[0]/g.shape[1])
            sy=cy-th*.5-extent-.022*L
            sy=b['script_y']*H if 'script_y' in b else max(sy,extent+.025*H)
            paint(frame,resize(sg,width,sh),X-(1-q)*.14*W,sy,ink,q,angle,b.get('script_shadow',False))
    else:raise ValueError('Unknown layout '+kind)

def color_args(plate):
    """OpenCV hands us RGB. Go back through the matrix it used, or every hue in the plate shifts."""
    raw=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=color_space,color_transfer','-of','json',plate])
    st=json.loads(raw)['streams'][0];space=st.get('color_space','unknown')
    if st.get('color_transfer') in ('smpte2084','arib-std-b67') or space.startswith('bt2020'):
        raise ValueError('This plate is HDR. Convert it to SDR BT.709 first, see "Prepare the plate" in tools.md')
    if space in ('smpte170m','bt470bg'):return 'bt601',space
    return ('bt709' if space=='bt709' else 'bt601'),'bt709'

def check_plan(beats,length,matte):
    prev=0
    for n,b in enumerate(beats):
        def bad(why):raise ValueError(f'Beat {n} (frames {b["in_f"]}-{b["out_f"]}): {why}')
        if not prev<=b['in_f']<b['out_f']<=length:bad(f'overlapping, empty or past the last frame {length}')
        if b.get('behind') and not matte:bad('"behind" needs --matte. Make one with matte.py')
        if b['layout'] in ('quiet','arch','stack','stream') and not b.get('words'):bad(b['layout']+' needs timed words')
        if b['layout'] in ('room','wall','lockup') and not (b.get('title') or b.get('words')):bad('needs a title or words')
        if b.get('words') and not 0<=b.get('focus',0)<len(b['words']):bad('focus is outside its words')
        if b['layout']=='stream' and not (b.get('path') or b.get('path_keys')):bad('stream needs path or path_keys. matte.py path can trace one')
        prev=b['out_f']

def pick_stills(spec,beats,length):
    if spec!='auto':return sorted({min(length-1,max(0,int(x))) for x in spec.split(',')})
    picks=set()
    for b in beats:
        if b['layout']=='clean':continue
        fs=[w['f'] for w in b.get('words',[])]+[b[k] for k in ('hit_f','sides_f','script_f') if k in b]
        last=max(fs,default=b['in_f'])
        settled=min(b['out_f']-1,last+max(3,(b['out_f']-last)//2))
        picks.update((min(b['out_f']-1,b['in_f']+(b['out_f']-b['in_f'])//4),settled))
    picks=sorted(picks)
    if not picks:raise ValueError('No lettered beats to preview. Pass frame numbers to --stills')
    return picks if len(picks)<=24 else [picks[round(k*(len(picks)-1)/23)] for k in range(24)]

def contact_sheet(shots,out):
    h,w=shots[0][1].shape[:2];cols=min(len(shots),6 if h>w else 3)
    tw=1800//cols;th=round(tw*h/w);rows=math.ceil(len(shots)/cols)
    sheet=np.full((rows*(th+34),cols*tw,3),24,np.uint8)
    for k,(i,f) in enumerate(shots):
        x,y=k%cols*tw,k//cols*(th+34)
        sheet[y+34:y+34+th,x:x+tw]=cv.resize(f,(tw,th),interpolation=cv.INTER_AREA)
        cv.putText(sheet,f'f{i}',(x+8,y+25),cv.FONT_HERSHEY_SIMPLEX,.8,(255,255,255),2,cv.LINE_AA)
    if not cv.imwrite(out,sheet):raise ValueError('Cannot write '+out)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plate');p.add_argument('plan');p.add_argument('out');p.add_argument('--matte')
    p.add_argument('--stills',help='Write a contact sheet image instead of a video. "auto" or frame numbers such as 12,40,77')
    a=p.parse_args();data=read(a.plan); beats=data['beats'];fps=float(Fraction(str(data['fps'])))
    cap=cv.VideoCapture(a.plate)
    if not cap.isOpened():raise ValueError('Cannot open plate')
    width,height=int(cap.get(3)),int(cap.get(4)); length=int(cap.get(7))
    if abs(cap.get(5)-fps)>.003 or width%2 or height%2:
        raise ValueError(f'Plate is {width}x{height} at {cap.get(5):.3f} fps, plan says {fps:.3f}. Prepare an even-sized, constant-frame-rate plate, see "Prepare the plate" in tools.md')
    if Path(a.out).resolve() in {Path(x).resolve() for x in [a.plate,a.plan,a.matte] if x}:raise ValueError('Choose a new output path')
    matte=cv.VideoCapture(a.matte) if a.matte else None
    if matte is not None and (not matte.isOpened() or abs(matte.get(5)-fps)>.003 or abs(matte.get(3)/matte.get(4)-width/height)>.004):
        raise ValueError('Matte must be synchronized to the plate with matching aspect and fps')
    for b in beats:
        # A traced path can stay in its own file, named relative to the plan.
        if isinstance(b.get('path_keys'),str):b['path_keys']=read(Path(a.plan).parent/b['path_keys'])
    check_plan(beats,length,matte is not None)
    if any('\u0c00'<=ch<='\u0c7f' for ch in json.dumps(beats,ensure_ascii=False)) and not features.check('raqm'):
        raise ValueError('Telugu requires shaping. Use a RAQM-enabled Pillow or precompose with HarfBuzz/Chromium.')
    hues=sample_hues(a.plate) if any(b.get('look',data.get('look','auto'))=='auto' and b['layout']!='clean' for b in beats) else []
    j=0;active=None;b=fonts=None
    def composite(frame,m,i):
        nonlocal j,active,b,fonts
        while j<len(beats) and beats[j]['out_f']<=i:j+=1
        if j>=len(beats) or beats[j]['in_f']>i:return frame
        if active!=j:
            raw=beats[j]
            center=raw.get('y',{'quiet':.646,'arch':.27,'wall':.284}.get(raw['layout'],.47))
            row=max(0,min(height-1,int(height*center)))
            band=frame[max(0,row-height//10):row+height//10+1:6,::6,::-1]
            b=resolve(data,raw,hues,hex_color(np.median(band,axis=(0,1))))
            fonts={key:auto_font(b['fonts'],key,b['faces'].get(key)) for key in FONTS}
            active=j
        front=frame.copy() if b.get('behind') else None
        if 'bg' in b:frame[:]=rgb(b['bg'])
        if b.get('mono'):frame=cv.cvtColor(cv.cvtColor(frame,cv.COLOR_BGR2GRAY),cv.COLOR_GRAY2BGR)
        draw(frame,b,i,fps,fonts)
        if front is not None:
            mask=cv.resize(m[:,:,0],(width,height))[:,:,None].astype(np.float32)/255
            frame=np.clip(frame*(1-mask)+front*mask,0,255).astype(np.uint8)
        return frame
    def frames(wanted=None):
        for i in range(length):
            if wanted is not None and i>max(wanted):return
            skip=wanted is not None and i not in wanted
            if skip:
                cap.grab()
                if matte is not None:matte.grab()
                continue
            ok,frame=cap.read();m=None
            if not ok:return
            if matte is not None:
                valid,m=matte.read()
                if not valid:raise ValueError('Short matte at frame '+str(i))
            yield i,composite(frame,m,i)
    if a.stills:
        wanted=pick_stills(a.stills,beats,length)
        shots=[]
        # Colours are resolved on each beat's first drawn frame, so draw that frame too.
        firsts={next(b_['in_f'] for b_ in beats if b_['in_f']<=i<b_['out_f']) for i in wanted if any(b_['in_f']<=i<b_['out_f'] for b_ in beats)}
        for i,f in frames(set(wanted)|firsts):
            if i in wanted:shots.append((i,f.copy()))
        contact_sheet(shots,a.out)
        print(f'Contact sheet of frames {", ".join(map(str,wanted))}: {a.out}')
        return
    if Path(a.out).exists():raise FileExistsError('Use a fresh output file')
    matrix,tag=color_args(a.plate)
    cmd=['ffmpeg','-v','error','-nostdin','-n','-f','rawvideo','-pix_fmt','bgr24','-s',f'{width}x{height}','-r',str(data['fps']),'-i','pipe:0','-i',a.plate,'-map','0:v:0','-map','1:a:0?',
         '-vf',f'scale=out_color_matrix={matrix}:out_range=tv,format=yuv420p,setparams=range=tv:color_primaries={tag}:color_trc={tag}:colorspace={tag}',
         '-colorspace',tag,'-color_primaries',tag,'-color_trc',tag,'-color_range','tv',
         '-c:v','libx264','-preset','fast','-crf','16','-c:a','aac','-b:a','192k','-movflags','+faststart',a.out]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    count=0
    try:
        for i,frame in frames():
            proc.stdin.write(frame.tobytes());count+=1
    finally:
        cap.release()
        if matte is not None:matte.release()
        proc.stdin.close(); status=proc.wait()
    if status or count!=length:raise RuntimeError(f'Partial output, decoded {count}/{length}, encoder status {status}')
    print(f'Rendered {count} frames at {data["fps"]} fps')

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,RuntimeError) as exc:sys.exit(f'{type(exc).__name__}: {exc}')
