import os,sys,struct,hashlib
M=sys.argv[1]; OUT=sys.argv[2]
def cdhashes_of(path):
    try:
        with open(path,'rb') as f: data=f.read()
    except: return []
    if len(data)<4: return []
    magic=struct.unpack_from('>I',data,0)[0]
    slices=[]
    if magic==0xcafebabe:  # fat
        n=struct.unpack_from('>I',data,4)[0]
        for i in range(n):
            off,size=struct.unpack_from('>II',data,8+i*20+8)
            slices.append((off,size))
    elif magic in (0xfeedfacf,0xcffaedfe,0xfeedface,0xcefaedfe):
        slices.append((0,len(data)))
    else: return []
    out=[]
    for off,size in slices:
        try:
            m=struct.unpack_from('<I',data,off)[0]
            if m not in (0xfeedfacf,0xfeedface): continue
            is64=(m==0xfeedfacf)
            ncmds=struct.unpack_from('<I',data,off+16)[0]
            lc=off+(32 if is64 else 28)
            for _ in range(ncmds):
                cmd,csz=struct.unpack_from('<II',data,lc)
                if cmd==0x1d:  # LC_CODE_SIGNATURE
                    do,ds=struct.unpack_from('<II',data,lc+8)
                    sb=off+do
                    sm,slen,cnt=struct.unpack_from('>III',data,sb)
                    if sm!=0xfade0cc0: break
                    best=None
                    for j in range(cnt):
                        t,o2=struct.unpack_from('>II',data,sb+12+j*8)
                        bo=sb+o2
                        bm=struct.unpack_from('>I',data,bo)[0]
                        if bm==0xfade0c02:  # CodeDirectory
                            blen=struct.unpack_from('>I',data,bo+4)[0]
                            htype=data[bo+37]
                            cd=data[bo:bo+blen]
                            h=hashlib.sha256(cd).digest()[:20] if htype==2 else (hashlib.sha1(cd).digest()[:20] if htype==1 else None)
                            if h and htype==2: best=h
                            if h and best is None: best=h
                    if best: out.append(best)
                    break
                lc+=csz
        except: pass
    return out

seen=set()
cnt_f=0
for root,dirs,files in os.walk(M):
    for fn in files:
        p=os.path.join(root,fn)
        if os.path.islink(p): continue
        for h in cdhashes_of(p):
            seen.add(h); 
        cnt_f+=1
print("files scanned",cnt_f,"unique cdhashes",len(seen),file=sys.stderr)
# add pivinit
piv=os.environ.get('PIVINIT')
if piv:
    for h in cdhashes_of(piv): seen.add(h)
hs=sorted(seen)
# tc v1: uint32 version, uuid[16], uint32 count, entries(cdhash[20]+hashType(1)+flags(1))
import uuid as U
hdr=struct.pack('<I',1)+U.uuid4().bytes+struct.pack('<I',len(hs))
body=b''.join(h+bytes([2,0]) for h in hs)
open(OUT,'wb').write(hdr+body)
print("wrote",OUT,"entries",len(hs),"size",len(hdr+body),file=sys.stderr)
