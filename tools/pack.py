import sys,os,struct,numpy as np
from PIL import Image
D=sys.argv[1]
for n in ['height','backdrop','bld','roads','trees','parks']:
    b=open(os.path.join(D,n+'.bin'),'rb').read()
    a=struct.pack('<I',len(b))+b; W=2048; rows=(len(a)+W-1)//W
    arr=np.frombuffer(a+b'\0'*(rows*W-len(a)),np.uint8).reshape(rows,W)
    Image.fromarray(arr,'L').save(os.path.join(D,n+'.png'),optimize=True)
    print(n,len(b),os.path.getsize(os.path.join(D,n+'.png')))
