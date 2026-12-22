"""Find visual-change and audio-onset candidates in a local short, optionally alongside a reference."""
import argparse,json,math,re,subprocess,statistics
from pathlib import Path
import numpy as np

def command(*cmd):
    return subprocess.check_output(cmd,stdin=subprocess.DEVNULL)

def onsets(path):
    pcm=np.frombuffer(command('ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:a:0',
            '-ac','1','-ar','16000','-f','f32le','-'),np.float32)
    if len(pcm)<1000:return []
    # 50 ms Hann windows with a 10 ms hop. Score positive log-spectrum change.
    frames=np.lib.stride_tricks.sliding_window_view(pcm,800)[::160]
    chunks=[]
    for i in range(0,len(frames),1500):
        spec=np.log1p(np.abs(np.fft.rfft(frames[i:i+1501]*np.hanning(800),axis=1)))
        chunks.append(np.maximum(np.diff(spec,axis=0),0).mean(axis=1))
    dif=np.concatenate(chunks)
    if not len(dif):return []
    floor=np.median(dif)
    threshold=max(1e-5,floor+1.5*np.median(np.abs(dif-floor)))
    peaks=[]
    for i in np.argsort(-dif):
        if dif[i]<threshold:break
        if all(abs(int(i)-j)>12 for j in peaks):peaks.append(int(i))
        if len(peaks)>=max(1,round(len(pcm)/16000*1.3)):break
    return [round(i*.01+.03,2) for i in peaks]

def scan(path):
    meta=json.loads(command('ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)))
    v=next(s for s in meta['streams'] if s['codec_type']=='video')
    sound=any(s['codec_type']=='audio' for s in meta['streams'])
    duration=float(v.get('duration') or meta['format']['duration'])
    log=command('ffmpeg','-nostdin','-v','error','-filter_threads','1','-i',str(path),'-map','0:v:0',
        '-vf','scale=160:160:force_original_aspect_ratio=decrease,format=yuv420p,scdet,signalstats,metadata=print:file=-',
        '-an','-f','null','-').decode()
    scores=[];lum=[];sat=[];n=0;start=0
    for line in log.splitlines():
        if line.startswith('frame:'):
            t=float(line.split('pts_time:')[-1])
            if n==0:start=t
            t-=start;n+=1
        elif line.startswith('lavfi.scd.score=') and float(line.split('=')[1])>=10 and n>1:
            if not scores or t-scores[-1]>=.20:scores.append(t)
        elif line.startswith('lavfi.signalstats.YAVG='):lum.append(float(line.split('=')[1]))
        elif line.startswith('lavfi.signalstats.SATAVG='):sat.append(float(line.split('=')[1]))
    if not lum or len(lum)!=n:raise ValueError('Could not measure all video frames')
    return dict(duration_s=round(duration,3),frames=n,mean_y=round(statistics.mean(lum),2),
        mean_sat=round(statistics.mean(sat),2),visual_s=[round(t,3) for t in scores],
        audio_ranked_s=onsets(path) if sound else [],has_audio=sound)

def summary(row):
    d=row['duration_s'];c=row['visual_s']
    return dict(visual_candidates_per_10s=round(len(c)*10/d,2),
         visual_candidates_in_first_3s=sum(t<3 for t in c),mean_y=row['mean_y'],mean_sat=row['mean_sat'])

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clip',type=Path);p.add_argument('out',type=Path);p.add_argument('--ref')
    a=p.parse_args()
    if a.out.resolve()==a.clip.resolve():p.error('Use a separate output path')
    data={'clip':scan(a.clip)}
    if a.ref:
        index=json.loads((Path(__file__).resolve().parents[1]/'references/signals.json').read_text(encoding='utf-8'))
        if a.ref not in index:p.error('Use a shortcode from reels.md')
        data['reference']=index[a.ref]
    data['overview']={k:summary(v) for k,v in data.items()}
    a.out.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print(json.dumps(data['overview'],indent=2))
