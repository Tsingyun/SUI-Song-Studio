"""Evaluate cached feature/reference pairs supplied explicitly by the operator.

python probes/field_eval.py features.npz reviewed.json [features2.npz reviewed2.json ...]
The reference must be the same recording and clock. Only cut_start_abs and
cut_end_abs in seconds are treated as references, never rough speech times.
"""
import argparse,json
from pathlib import Path

import numpy as np
from detection_eval import pair
from studio.detection import ranked


def evaluate(paths):
    all_scores=[]
    total=0
    proposed=0
    for features,review in zip(paths[::2],paths[1::2]):
        songs=json.loads(review.read_text(encoding='utf-8-sig'))['songs']
        refs=[(s['cut_start_abs'],s['cut_end_abs']) for s in songs
              if not s.get('needs_review') and s.get('cut_start_abs') is not None
              and s.get('cut_end_abs') is not None]
        if not refs:raise ValueError('缺少可核对的成片切点')
        with np.load(features,allow_pickle=False) as f:
            spans=ranked(f['features'],peaks=f['fine'])
        result=pair(refs,spans)
        total+=len(refs)
        proposed+=len(spans)
        all_scores.extend(result.values())
        print('references',len(refs),'clips',len(spans),'unmatched references',
              sorted(set(range(len(refs)))-set(result)))
    print('pairs',len(all_scores),'of',total,'unmatched candidates',proposed-len(all_scores))
    if all_scores:print('median IoU, start and end error (s)',np.median(all_scores,axis=0))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',type=Path,nargs='+')
    paths=parser.parse_args().paths
    if len(paths)%2:parser.error('需要成对的 NPZ、JSON 路径')
    evaluate(paths)
