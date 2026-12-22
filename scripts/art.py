"""Resolve a project look independently of the fitted timing model."""
from pathlib import Path
import colorsys
import json
import math

LOOKS=json.loads((Path(__file__).resolve().parents[1]/'references'/'looks.json').read_text(encoding='utf-8-sig'))
ROLES=('field','ink','accent','second','third')
FONTS=('display','body','heavy','italic')

def apply_direction(plan,direction):
    """Map a visual decision to the phrase containing a particular source word."""
    for key in ('look','palette','fonts','entry','rise','case','fit','brief'):
        if key in direction:plan[key]=direction[key]
    if plan.get('look','auto') not in LOOKS:raise ValueError('Unknown project look')
    beats=plan['beats']
    used=set()
    for shot in direction.get('shots',[]):
        idx=shot['at_word']
        beat=next((b for b in beats if b['first']<=idx<b['stop']),None)
        if not beat:raise ValueError(f'No word at index {idx}')
        if beat['first'] in used:raise ValueError(f'Two shot decisions share one phrase at word {idx}. Split it with --cut, or use word_styles.')
        used.add(beat['first'])
        overrides={k:v for k,v in shot.items() if k!='at_word'}
        protected={'first','stop','in_f','out_f','words','text','focus','review'}
        if protected & overrides.keys():raise ValueError('Keep source words and timing in the transcript. Use title for separate display copy.')
        beat.update(overrides)
        beat['focus']=idx-beat['first']
        if beat.get('look','auto') not in LOOKS:raise ValueError('Unknown shot look')
    ws=[w for b in beats for w in b['words']]
    for idx,style in direction.get('word_styles',{}).items():
        if not 0<=int(idx)<len(ws) or set(style)-{'color','font'}:raise ValueError('Use a valid source word index and color or font')
        ws[int(idx)].update(style)
    return plan

def hex_color(seq):
    return '#'+''.join(f'{int(round(x)):02X}' for x in seq)

def luma(s):
    vals=[i/255 for i in bytes.fromhex(s[1:])]
    lin=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in vals]
    return sum(a*b for a,b in zip(lin,(.2126,.7152,.0722)))

def contrast(c1,c2):
    a,b=sorted((luma(c1),luma(c2)))
    return (b+.05)/(a+.05)

def sample_hues(plate):
    """Choose chromatic families once per edit. Do not cycle them on each word."""
    import cv2 as cv
    import numpy as np
    cap=cv.VideoCapture(str(plate))
    totals=np.zeros(24,dtype=float)
    count=int(cap.get(cv.CAP_PROP_FRAME_COUNT))
    try:
        for i in range(9):
            cap.set(cv.CAP_PROP_POS_FRAMES,int((i+.5)*count/9))
            ok,img=cap.read()
            if not ok:continue
            h,s,v=cv.split(cv.cvtColor(cv.resize(img,(90,90),interpolation=cv.INTER_AREA),cv.COLOR_BGR2HSV))
            mask=(s>50)&(v>42)&(v<252)
            totals+=np.histogram(h[mask],bins=24,range=(0,180),weights=s[mask].astype(float)/255)[0]
    finally:cap.release()
    selected=[]
    for k in np.argsort(-totals):
        if totals[k]<max(45,.04*totals.max()) or len(selected)==3:break
        hue=(float(k)+.5)/24
        if all(min(abs(hue-x),1-abs(hue-x))>.10 for x in selected):selected.append(hue)
    return selected

def legible(color,field,target):
    if contrast(color,field)>=target:return color
    endpoint=max(('#FFFFFF','#000000'),key=lambda c:contrast(c,field))
    for step in range(1,11):
        mix=hex_color([a+(b-a)*step/10 for a,b in zip(bytes.fromhex(color[1:]),bytes.fromhex(endpoint[1:]))])
        if contrast(mix,field)>=target:return mix
    return endpoint

def resolve(data,beat,hues,backdrop):
    """Resolve once at the start of a beat. Respect explicit colors exactly."""
    look=beat.get('look',data.get('look','auto'))
    preset=LOOKS[look]
    out={k:preset[k] for k in ('entry','rise','case','fit') if k in preset}
    out.update({k:data[k] for k in ('entry','rise','case','fit') if k in data})
    out.update(beat)
    overrides={**data.get('palette',{}),**beat.get('palette',{})}
    palette={'field':'#111317','ink':'#FCFCFA','accent':'#E4E7EA','second':'#D3D6DA','third':'#F7F9FA'}
    if look=='auto':
        for k,hue in zip(('accent','second','third'),hues):
            palette[k]=hex_color([255*n for n in colorsys.hsv_to_rgb(hue,.68,.94)])
    else:palette.update({k:preset[k] for k in ROLES})
    palette.update(overrides)
    for name,color in palette.items():
        if not isinstance(color,str) or not color.startswith('#') or len(color)!=7 or len(bytes.fromhex(color[1:]))!=3:
            raise ValueError(f'Invalid palette value for {name}. Use #RRGGBB.')
    def color(s):
        if s.startswith('@'):return palette[s[1:]]
        if len(s)!=7 or not s.startswith('#'):raise ValueError(f'Use #RRGGBB or @role for {s}')
        bytes.fromhex(s[1:])
        return s
    if 'bg' in out:out['bg']=color(out['bg'])
    field=out.get('bg',backdrop)
    if field is not None:
        for k in ('ink','accent','second','third'):
            if k not in overrides:
                palette[k]=legible(palette[k],field,4.5 if k=='ink' or out['layout'] in ('arch','quiet') else 3)
    for k in ('ink','accent','second','third'):
        out[k]=color(out.get(k,'@'+k))
    for k in ('left_ink','right_ink'):
        if k in out:out[k]=color(out[k])
    out['words']=[{**w,'color':color(w['color'])} if 'color' in w else w.copy() for w in out.get('words',[])]
    out['faces']=preset.get('faces',{})
    out['fonts']={**data.get('fonts',{}),**beat.get('fonts',{})}
    if out.get('entry','lift') not in ('cut','lift','slide','slam','bounce'):raise ValueError('Invalid entry')
    if out.get('case','upper') not in ('upper','keep'):raise ValueError('Invalid case')
    if out.get('fit','stretch') not in ('stretch','natural'):raise ValueError('Invalid fit')
    if not 0<=float(out.get('rise',.16))<math.inf:raise ValueError('Invalid rise time')
    return out
