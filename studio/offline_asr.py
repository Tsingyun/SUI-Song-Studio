"""Standalone opt-in child. Only use the locally installed model."""
import sys,os,json,wave
from pathlib import Path

def offline(name,args):
    if name in ('socket.connect','socket.getaddrinfo'):
        raise PermissionError('offline')

def tokens_for(engine,samples):
    # 24 s ownership with 3 s context on each side. Emit clip time once.
    step=24*16000
    tokens=[]
    for left in range(0,len(samples),step):
        start=max(0,left-48000)
        end=min(len(samples),left+step+48000)
        if end-start<1600:continue
        records=engine.generate(input=samples[start:end],output_timestamp=True,batch_size_s=60)
        for item in records:
            chars=[x for x in item.get('text','') if x.isalnum()]
            times=item.get('timestamp') or []
            if len(chars)!=len(times):continue
            for c,pair in zip(chars,times):
                ms=start//16+round(pair[0])
                if left<=ms*16<min(left+step,end) and (not tokens or ms>tokens[-1][1]):
                    tokens.append([c,ms])
    return tokens

if __name__=='__main__':
    sys.addaudithook(offline)
    os.environ.update(HF_HUB_OFFLINE='1',MODELSCOPE_OFFLINE='1',CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='4')
    import numpy as np
    from funasr import AutoModel
    model,audio,result=sys.argv[1:]
    with wave.open(audio,'rb') as wav:
        if (wav.getframerate(),wav.getnchannels(),wav.getsampwidth())!=(16000,1,2):
            raise ValueError('Expected mono 16 kHz PCM')
        samples=np.frombuffer(wav.readframes(wav.getnframes()),dtype='<i2').astype('f4')/32768
    engine=AutoModel(model=model,device='cpu',disable_update=True,trust_remote_code=False,ncpu=4)
    Path(result).write_text(json.dumps(tokens_for(engine,samples)),encoding='utf8')

