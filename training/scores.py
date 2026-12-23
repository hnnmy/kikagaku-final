"""AP では並び順を、F1 ではしきい値で区切った判定結果を調べる。しきい値は検証時に決める。"""
import numpy as np
from sklearn.metrics import average_precision_score


def fast_ap(y, scores):
    """タグごとに、正解が現れた順位での適合率を平均する。"""
    # 転置して 1 行を 1 タグにする。スコアの高い録音から、正解も同じ順に並べる。
    n=len(y)
    est=scores.T.copy()
    order=np.argsort(-est,axis=1,kind='stable')
    s=np.take_along_axis(est,order,axis=1)
    pos=np.take_along_axis(y.T,order,axis=1)
    # 例として上から ○×○ なら、そこまでの正解数は 1, 1, 2。適合率は 1, 1/2, 2/3。
    cumulative=pos.cumsum(axis=1,dtype='int32')
    precision=cumulative/np.arange(1,n+1)
    equal=s[:,:-1]==s[:,1:]
    if equal.any():
        # 同点の途中では区切れない。右から最小値をたどり、同点の末尾の位置を探す。
        # 例としてスコアが [0.9, 0.9, 0.5] なら、参照先は [1, 1, 2]。
        i=np.broadcast_to(np.arange(n,dtype='int32'),s.shape).copy()
        i[:,:-1][equal]=n
        last=np.minimum.accumulate(i[:,::-1],axis=1)[:,::-1]
        precision=np.take_along_axis(precision,last,axis=1)
    # 正解の位置だけを足す。同点なしの ○×○ なら AP は (1 + 2/3) / 2。
    return (precision*pos).sum(axis=1)/np.maximum(1,cumulative[:,-1])


def threshold(y,scores):
    """全録音・全タグを一列にして、micro-F1 が最大になる境目を探す。"""
    order=np.argsort(-scores.ravel(),kind='stable')
    s=scores.ravel()[order]
    tp=y.ravel()[order].cumsum()
    # 上から k 個を「あり」とすれば、F1 = 2 × 的中数 / (k + 正解の総数)。
    f1=(2.0*tp)/(np.arange(1,len(tp)+1)+tp[-1])
    # 判定は「以上」なので同点の末尾だけが候補。F1 が同じなら先頭（高いしきい値）を取る。
    f1[:-1][s[:-1]==s[1:]]=-1
    return float(s[np.argmax(f1)])


def metrics(y,scores,t=None):
    assert y.shape==scores.shape and np.isfinite(scores).all()
    # 学習中の自前の AP と、最後に集計する scikit-learn の AP を照合する。
    ap=average_precision_score(y,scores,average=None)
    assert np.allclose(ap,fast_ap(y,scores),rtol=1e-6,atol=1e-7)
    # 評価時は検証で決めた t が渡ってくるので、ここでは探し直さない。
    if t is None: t=threshold(y,scores)
    pred=scores>=t
    tp=(pred & y.astype(bool)).sum(axis=0)
    p=pred.sum(axis=0)
    a=y.sum(axis=0)
    # ここではタグごとに上位 10 件の録音を見る。画面では逆に、録音ごとに上位 5 タグを表示する。
    ranked=np.take_along_axis(y,np.argsort(-scores,axis=0,kind='stable')[:10],axis=0)
    out=dict(macro_ap=float(ap.mean()),micro_ap=float(average_precision_score(y,scores,average='micro')),
             threshold=float(t),micro_precision=float(tp.sum()/max(1,p.sum())),micro_recall=float(tp.sum()/a.sum()),
             micro_f1=float(2*tp.sum()/(a.sum()+p.sum())),macro_f1=float((2*tp/(a+p)).mean()),
             empty_rate=float((~pred.any(axis=1)).mean()),zero_f1_labels=int((tp==0).sum()),
             mean_tags=float(p.sum()/len(y)),mean_precision_at_10=float(ranked.mean()))
    return out,ap
