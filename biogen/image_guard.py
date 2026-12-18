"""Reject unusable input photos before closed-set recognition."""
from PIL import Image,ImageOps
import numpy as np

def inspect(path):
    with Image.open(path) as source:
        size=source.size
        image=ImageOps.exif_transpose(source).convert('RGB');image.thumbnail((256,256))
    rgb=np.asarray(image,dtype=np.float32);gray=.299*rgb[:,:,0]+.587*rgb[:,:,1]+.114*rgb[:,:,2]
    hist=np.histogram(gray,bins=64,range=(0,256))[0].astype(float);p=hist[hist>0]/gray.size
    entropy=float(-(p*np.log2(p)).sum());spread=float(np.percentile(gray,99)-np.percentile(gray,1))
    grain=float((np.abs(np.diff(gray,axis=0)).mean()+np.abs(np.diff(gray,axis=1)).mean())/2)
    reasons=[]
    if min(size)<64:reasons.append('The photo is too small for recognition. Upload at least 64 pixels on each side.')
    if spread<12 or float(gray.std())<4:reasons.append('The image is blank or has too little visual detail to identify a specimen.')
    if entropy<1.3:reasons.append('The image contains too little photographic information for recognition.')
    if grain>45 and entropy>5.5:reasons.append('The image resembles random noise rather than a usable specimen photograph.')
    return dict(usable=not reasons,reasons=reasons,entropy=round(entropy,3),tone_spread=round(spread,3),grain=round(grain,3))
