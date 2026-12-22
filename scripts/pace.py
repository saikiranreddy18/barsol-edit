"""Make an editable, frame-aligned cue sheet from the final dialogue cut."""
import argparse, json, math, re, sys
from art import apply_direction, LOOKS
from pathlib import Path
from fractions import Fraction

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

def transcribe(a):
    from faster_whisper import WhisperModel
    try: model=WhisperModel(a.model,device='cpu',compute_type='int8',local_files_only=not a.download)
    except (OSError,ValueError) as exc:
        hint='could not be downloaded, check network access' if a.download else 'is not cached, rerun with --download'
        raise ValueError(f'Whisper model {a.model} {hint}') from exc
    # Decode with ffmpeg ourselves. faster-whisper's own reader breaks on some PyAV versions.
    import subprocess, numpy as np
    raw=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(a.file),'-map','0:a:0','-ac','1','-ar','16000','-f','f32le','-'],capture_output=True)
    if raw.returncode or not raw.stdout: raise ValueError('No readable audio track in '+str(a.file))
    segs,info=model.transcribe(np.frombuffer(raw.stdout,np.float32),language=a.language,word_timestamps=True,
        condition_on_previous_text=False,beam_size=3,vad_filter=True)
    words=[{'start':round(w.start,4),'end':round(w.end,4),'word':w.word.strip(),
            'confidence':round(w.probability,3)} for s in segs for w in s.words if w.word.strip()]
    if not words: raise ValueError('No speech detected. Inspect audio or use the action-led workflow.')
    save(a.output,words)
    print(len(words),'tokens',info.language,'- review proper nouns, timing and line breaks before planning')

def distribution(mode,ref):
    data=read(Path(__file__).resolve().parents[1]/'references/timing.json')
    if not ref: return data['families'][mode]
    r=data['reviewed'][ref]
    out={}
    for phase in ['open','body']:
        logs=[math.log(b-a) for a,b in zip(r['seconds'],r['seconds'][1:]) if (a<3)==(phase=='open')]
        parent=data['families'][r['family']][phase]
        # Shrink sparse single-reference estimates toward the relevant family.
        out[phase]={'log_mean':(sum(logs)+3*parent['log_mean'])/(len(logs)+3),
                    'log_sd':parent['log_sd']}
    return out

def score_blocks(words,fps,mode,ref=None,breaks=()):
    fit=distribution(mode,ref)
    n=len(words)
    if not n: raise ValueError('Word list is empty')
    if any(not str(w['word']).strip() or not (0<=w['start']<=w['end']<math.inf) or
           (i and w['start']<words[i-1]['start']) for i,w in enumerate(words)):
        raise ValueError('Use nonempty, chronological words with finite start and end in seconds')
    bounds=set(breaks)
    if any(i<0 or i>=n for i in bounds): raise ValueError('Break index outside word list')
    for i in range(1,n):
        if words[i]['start']-words[i-1]['end']>=.48: bounds.add(i)
    # Frame alignment is always from absolute times, so no accumulated frame rounding drift.
    frame=lambda t:round(t*fps)
    def end(j):
        last=words[j-1]['end']
        if j<n: return min(words[j]['start'],last+.24)
        return last
    dp=[(float('inf'),None)]*(n+1)
    dp[0]=(0,None)
    for i in range(n):
        if not math.isfinite(dp[i][0]): continue
        t=words[i]['start']
        phase='open' if t-words[0]['start']<3 else 'body'
        param=fit[phase]
        for j in range(i+1,min(n,i+12)+1):
            if j>i+1 and j-1 in bounds: break
            dur=end(j)-t
            if dur<=0 or frame(end(j))<=frame(t): continue
            # A semantic boundary is cheaper than interrupting a clause. Avoid orphaned function words.
            z=(math.log(dur)-param['log_mean'])/max(.32,param['log_sd'])
            tail=words[j-1]['word'].strip()
            gap=words[j]['start']-words[j-1]['end'] if j<n else 0
            boundary=(1.35 if re.search(r'[.!?।…]$',tail) else .75 if re.search(r'[,—:]$',tail) else 0)
            split_penalty=sum(1.8 for k in range(i,j-1) if re.search(r'[.!?।]$',words[k]['word']))
            orphan=1.45 if j<n and tail.lower() in {'a','an','the','to','for','of','and','your','my','in','with','or','by'} else 0
            cost=.42+.5*z*z+split_penalty+orphan-.95*boundary-min(.9,max(0,gap)*3)
            cost+=max(0,j-i-7)*.8+max(0,.36-dur)*5
            value=dp[i][0]+cost
            if value<dp[j][0]: dp[j]=(value,i)
    if dp[-1][1] is None: raise ValueError('Unresolvable timing. Repair zero-length spans or overlapping forced breaks.')
    spans=[]
    j=n
    while j:
        i=dp[j][1]; spans.append((i,j)); j=i
    result=[]
    for k,(i,j) in enumerate(reversed(spans)):
        tokens=words[i:j]
        a,b=frame(words[i]['start']),frame(end(j))
        # Heuristic focus only. The editor replaces it with the rhetorical stress.
        def weight(m):
            w=tokens[m]; txt=w['word'].strip('.,?!')
            return min(9,len(txt))*.27+min(.6,w['end']-w['start'])*2+1.7*bool(re.search(r'\d',txt))+.12*m
        hit=max(range(len(tokens)),key=weight)
        role='open' if k==0 else 'close' if k==len(spans)-1 else 'body'
        # Timing alone does not tell us whether a shot has room for an arc or a title.
        layout='quiet'
        result.append(dict(first=i,stop=j,in_f=a,out_f=b,role=role,layout=layout,
            text=' '.join(w['word'] for w in tokens),focus=hit,
            words=[dict(text=w['word'],f=min(b-1,max(a,frame(w['start'])))) for w in tokens],
            review=[i+m for m,w in enumerate(tokens) if w.get('confidence',1)<.65 or w['end']==w['start']]))
    return result

def stamp(frame,rate):
    ms=round(1000*frame/rate)
    s,ms=divmod(ms,1000);m,s=divmod(s,60);h,m=divmod(m,60)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def plan(a):
    words=read(a.words)
    fps=float(Fraction(a.fps))
    if not 1<=fps<=240: raise ValueError('Use a project frame rate between 1 and 240')
    beats=score_blocks(words,fps,a.mode,a.ref,a.cut)
    out=Path(a.output)
    direction=read(a.direction) if a.direction else {}
    if a.look: direction['look']=a.look
    save(out,apply_direction(dict(fps=a.fps,profile=a.ref or a.mode,look='auto',beats=beats),direction))
    captions=[]
    for k,b in enumerate(beats,1):
        captions.append(f"{k}\n{stamp(b['in_f'],fps)} --> {stamp(b['out_f'],fps)}\n{b['text']}\n")
    out.with_suffix('.srt').write_text('\n'.join(captions),encoding='utf-8')
    print(len(beats),'beats across',round(beats[-1]['out_f']/fps,2),'seconds. Review focus and layout before render.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    t=sub.add_parser('transcribe');t.add_argument('file');t.add_argument('output')
    t.add_argument('--model',default='small');t.add_argument('--language',default=None)
    t.add_argument('--download',action='store_true',help='Allow fetching an uncached Whisper model')
    s=sub.add_parser('plan');s.add_argument('words');s.add_argument('output')
    s.add_argument('--fps',default='30');s.add_argument('--mode',choices=['impact','story','proof'],default='impact')
    s.add_argument('--ref',help='One reviewed Instagram shortcode, see timing.json')
    s.add_argument('--look',choices=list(LOOKS),help='Visual starting point independent of timing')
    s.add_argument('--direction',help='Project art direction and shot choices anchored to source words')
    s.add_argument('--cut',type=int,nargs='*',default=[],help='Zero-based words which must start new beats')
    a=p.parse_args()
    try: (transcribe if a.cmd=='transcribe' else plan)(a)
    except (OSError,ValueError,KeyError,ImportError,ZeroDivisionError) as exc: sys.exit(f'{type(exc).__name__}: {exc}')

